# Copyright 2024 pal-robotics
# Copyright 2026 IIIA-CSIC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from pathlib import Path
import re
import time

from ament_index_python import get_resource
from communication_skills.action import Say
from hri_actions_msgs.msg import Intent
from hri_msgs.msg import Group, IdsList
from python_qt_binding import loadUi
from python_qt_binding.QtCore import pyqtSignal, QSize, Qt
from python_qt_binding.QtGui import QColor, QIcon, QPainter, QPixmap
from python_qt_binding.QtWidgets import (
    QActionGroup,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QTabBar,
    QTabWidget,
    QWidget,
)
from rclpy.action import ActionServer, GoalResponse
from rclpy.qos import QoSDurabilityPolicy, QoSProfile

from .chat_pane import ChatPane, GROUP_COLORS, GROUP_IDS

DEFAULT_SPEAKER_NAME = 'anonymous_speaker'

# ROS topic-name fragment: must start with a letter, then letters/digits/underscores.
_VALID_SPEAKER_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*$')

PKG_PATH = Path(get_resource('packages', 'rqt_chat')[1])
RESOURCE_PATH = PKG_PATH / 'share' / 'rqt_chat' / 'resource'


class ChatWidget(QWidget):
    # Cross-thread signals: ROS callbacks run in the rclpy executor thread
    # and emit these; Qt's queued connection delivers them on the GUI thread.
    intent_received = pyqtSignal(Intent)
    # (text, person_id, group_id) per the Say action request.
    say_received = pyqtSignal(str, str, str)

    def __init__(self, node, plugin):
        super().__init__()

        self._node = node
        self._plugin = plugin

        # Last-published members per group, for change detection.
        self._last_published_groups = {gid: [] for gid in GROUP_IDS}

        self._init_ui()
        self._init_ros()

        self._add_pane(DEFAULT_SPEAKER_NAME, closable=False)
        self._publish_speaker_list()

    def _init_ui(self):
        loadUi(str(RESOURCE_PATH / 'chat.ui'), self)

        self.tabs = QTabWidget(self)
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self._on_tab_close_requested)
        self.verticalLayout.addWidget(self.tabs)

        new_tab_btn = QPushButton(QIcon.fromTheme('list-add'), '', self.tabs)
        new_tab_btn.setFlat(True)
        new_tab_btn.setToolTip('New conversation')
        new_tab_btn.clicked.connect(self._on_new_tab_clicked)
        self.tabs.setCornerWidget(new_tab_btn)

        tab_bar = self.tabs.tabBar()
        tab_bar.setContextMenuPolicy(Qt.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self._on_tab_context_menu)

        self.intent_received.connect(self._on_intent_received)
        self.say_received.connect(self._on_say_received)

    def _init_ros(self):
        latching_qos = QoSProfile(
            depth=1,
            durability=QoSDurabilityPolicy.RMW_QOS_POLICY_DURABILITY_TRANSIENT_LOCAL)
        self.speaker_list_pub = self._node.create_publisher(
            IdsList, '/humans/voices/tracked', latching_qos)
        # depth=len(GROUP_IDS) so a late TRANSIENT_LOCAL subscriber can
        # recover the current state of every group from the replayed history.
        groups_qos = QoSProfile(
            depth=len(GROUP_IDS),
            durability=QoSDurabilityPolicy.RMW_QOS_POLICY_DURABILITY_TRANSIENT_LOCAL)
        self.groups_pub = self._node.create_publisher(
            Group, '/humans/interactions/groups', groups_qos)

        self.intents_sub = self._node.create_subscription(
            Intent, '/intents',
            self._on_intent_msg, 1)
        self._action_server = ActionServer(
            self._node, Say, '/tts/say', self._say_cb,
            goal_callback=self._goal_cb)

    # ---- Pane management -------------------------------------------------

    def _add_pane(self, speaker_id, closable=True):
        pane = ChatPane(self._node, speaker_id, RESOURCE_PATH, parent=self)
        pane.user_sent.connect(
            lambda text, source=pane: self._fanout_to_group(source, text))
        index = self.tabs.addTab(pane, speaker_id)
        self.tabs.setCurrentIndex(index)
        if not closable:
            # Hide the close button on this tab so the user can't ever end up
            # with zero conversations.
            for side in (QTabBar.LeftSide, QTabBar.RightSide):
                btn = self.tabs.tabBar().tabButton(index, side)
                if btn is not None:
                    btn.deleteLater()
                    self.tabs.tabBar().setTabButton(index, side, None)
        return pane

    def _all_panes(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]

    def _active_pane(self):
        return self.tabs.currentWidget()

    def _publish_speaker_list(self):
        ids = [p.speaker_id for p in self._all_panes()]
        self.speaker_list_pub.publish(IdsList(ids=ids))

    def _existing_speaker_ids(self):
        return {p.speaker_id for p in self._all_panes()}

    def _validate_speaker_id(self, candidate, *, exclude=None):
        """
        Return None if *candidate* is a usable speaker_id, else an error string.

        *exclude* is a name to skip during the duplicate check (so renaming
        a tab to its current name is allowed).
        """
        if not candidate:
            return 'Name cannot be empty.'
        if not _VALID_SPEAKER_RE.match(candidate):
            return ('Name must start with a letter and contain only letters, '
                    'digits, and underscores.')
        if candidate in self._existing_speaker_ids() - {exclude}:
            return f"A tab named '{candidate}' already exists."
        return None

    def _prompt_for_speaker_id(self, title, prompt, initial='', *, exclude=None):
        """Loop a QInputDialog until the user enters a valid name or cancels."""
        while True:
            text, ok = QInputDialog.getText(self, title, prompt, text=initial)
            if not ok:
                return None
            text = text.strip()
            err = self._validate_speaker_id(text, exclude=exclude)
            if err is None:
                return text
            QMessageBox.warning(self, 'Invalid name', err)
            initial = text

    def _on_new_tab_clicked(self):
        name = self._prompt_for_speaker_id(
            'New conversation', 'Speaker name:')
        if name is None:
            return
        self._add_pane(name)
        self._publish_speaker_list()

    def _on_tab_context_menu(self, pos):
        tab_bar = self.tabs.tabBar()
        index = tab_bar.tabAt(pos)
        if index < 0:
            return
        pane = self.tabs.widget(index)

        menu = QMenu(self)
        rename_action = menu.addAction('Rename...')
        menu.addSeparator()

        # Radio-style: exactly one of {Individual, group_a..group_d} is checked.
        group_actions = QActionGroup(menu)
        group_actions.setExclusive(True)

        def _add_group_action(label, group_id):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(pane.group_id == group_id)
            action.setData(group_id)
            if group_id is not None:
                action.setIcon(self._color_swatch(QColor(GROUP_COLORS[group_id])))
            group_actions.addAction(action)

        _add_group_action('Individual chat', None)
        for gid in GROUP_IDS:
            _add_group_action(f'Group {gid[-1].upper()}', gid)

        chosen = menu.exec_(tab_bar.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is rename_action:
            self._rename_tab(index)
        elif chosen in group_actions.actions():
            self._set_pane_group(index, chosen.data())

    def _on_tab_close_requested(self, index):
        pane = self.tabs.widget(index)
        if pane is None:
            return
        self.tabs.removeTab(index)
        pane.shutdown()
        pane.deleteLater()
        self._publish_speaker_list()
        self._publish_groups()

    def _rename_tab(self, index):
        pane = self.tabs.widget(index)
        old_name = pane.speaker_id
        new_name = self._prompt_for_speaker_id(
            'Rename conversation', 'Speaker name:',
            initial=old_name, exclude=old_name)
        if new_name is None or new_name == old_name:
            return
        pane.set_speaker_id(new_name)
        self.tabs.setTabText(index, new_name)
        self._publish_speaker_list()
        # Rename can change the member list of the group this pane belongs to.
        if pane.group_id is not None:
            self._publish_groups()

    # ---- In-group fan-out -----------------------------------------------

    def _fanout_to_group(self, source_pane, text):
        """Mirror a user's message into every other pane in the same group."""
        if source_pane.group_id is None:
            return
        for pane in self._all_panes():
            if pane is source_pane:
                continue
            if pane.group_id == source_pane.group_id:
                pane.display_peer_msg(text, source_pane.speaker_id)

    # ---- Groups ----------------------------------------------------------

    def _set_pane_group(self, index, group_id):
        pane = self.tabs.widget(index)
        if pane.group_id == group_id:
            return
        pane.set_group_id(group_id)
        self._apply_tab_tint(index, group_id)
        self._publish_groups()

    def _apply_tab_tint(self, index, group_id):
        tab_bar = self.tabs.tabBar()
        if group_id is None:
            tab_bar.setTabTextColor(index, QColor())  # invalid == default
            tab_bar.setTabIcon(index, QIcon())
            return
        color = QColor(GROUP_COLORS[group_id])
        tab_bar.setTabTextColor(index, color)
        tab_bar.setTabIcon(index, self._color_swatch(color))

    @staticmethod
    def _color_swatch(color, size=12):
        pixmap = QPixmap(QSize(size, size))
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, size, size)
        painter.end()
        return QIcon(pixmap)

    def _current_groups(self):
        groups = {gid: [] for gid in GROUP_IDS}
        for pane in self._all_panes():
            if pane.group_id is not None:
                groups[pane.group_id].append(pane.speaker_id)
        return {gid: sorted(members) for gid, members in groups.items()}

    def _publish_groups(self):
        current = self._current_groups()
        for gid, members in current.items():
            if members == self._last_published_groups[gid]:
                continue
            msg = Group()
            msg.header.stamp = self._node.get_clock().now().to_msg()
            msg.group_id = gid
            msg.members = members
            self.groups_pub.publish(msg)
            self._last_published_groups[gid] = list(members)

    # ---- Routing ---------------------------------------------------------

    # Trampoline so rclpy can introspect the signature; pyqtSignal.emit cannot.
    def _on_intent_msg(self, msg):
        self.intent_received.emit(msg)

    def _on_intent_received(self, msg):
        self._active_pane().display_intent(msg)

    def _on_say_received(self, text, person_id, group_id):
        for pane in self._route_say(person_id, group_id):
            pane.display_robot_msg(text)

    def _goal_cb(self, goal_request):
        """
        Pre-acceptance check: reject Say goals targeting an unknown/empty group.

        Per communication_skills/Say, group_id takes precedence over
        person_id; an empty group can't be expanded (we'd have no person
        list), so the caller is told upfront rather than the goal silently
        succeeding with no output.
        """
        gid = goal_request.group_id
        if gid and not self._group_has_members(gid):
            self._node.get_logger().warn(
                f"Say rejected: unknown or empty group '{gid}'.")
            return GoalResponse.REJECT
        return GoalResponse.ACCEPT

    def _group_has_members(self, group_id):
        if group_id not in GROUP_IDS:
            return False
        return any(p.group_id == group_id for p in self._all_panes())

    def _route_say(self, person_id, group_id):
        """
        Resolve an accepted Say request's target panes.

        group_id takes precedence over person_id. An unknown person_id
        auto-creates a pane; both empty broadcasts to every open pane.
        Unknown/empty groups are rejected upstream in _goal_cb.
        """
        if group_id:
            return [p for p in self._all_panes() if p.group_id == group_id]
        if person_id:
            for pane in self._all_panes():
                if pane.speaker_id == person_id:
                    return [pane]
            if self._validate_speaker_id(person_id) is not None:
                self._node.get_logger().warn(
                    f"Say targets invalid person_id '{person_id}'; dropping.")
                return []
            pane = self._add_pane(person_id)
            self._publish_speaker_list()
            return [pane]
        return list(self._all_panes())

    def _say_cb(self, goal_handle):
        req = goal_handle.request
        self.say_received.emit(req.input, req.person_id, req.group_id)

        # Say wraps the payloads in std_skills/Result and std_skills/Feedback,
        # exposed as nested 'result' and 'feedback' attributes.
        for word in req.input.split():
            feedback = Say.Feedback()
            feedback.feedback.data_str = word
            goal_handle.publish_feedback(feedback)
            self._node.get_logger().info(f'Robot saying <{word}>...')
            time.sleep(0.3)

        self._node.get_logger().info('Robot done speaking!')
        goal_handle.succeed()
        result = Say.Result()
        result.result.error_code = 0
        result.result.error_msg = ''
        return result
