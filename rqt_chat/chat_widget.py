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
from hri_actions_msgs.msg import Intent
from hri_msgs.msg import IdsList
from python_qt_binding import loadUi
from python_qt_binding.QtCore import pyqtSignal, Qt
from python_qt_binding.QtGui import QIcon
from python_qt_binding.QtWidgets import (
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QTabBar,
    QTabWidget,
    QWidget,
)
from rclpy.action import ActionServer
from rclpy.qos import QoSDurabilityPolicy, QoSProfile
from tts_msgs.action import TTS

from .chat_pane import ChatPane

DEFAULT_SPEAKER_NAME = 'anonymous_speaker'

# ROS topic-name fragment: must start with a letter, then letters/digits/underscores.
_VALID_SPEAKER_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*$')

PKG_PATH = Path(get_resource('packages', 'rqt_chat')[1])
RESOURCE_PATH = PKG_PATH / 'share' / 'rqt_chat' / 'resource'


class ChatWidget(QWidget):
    # Cross-thread signals: ROS callbacks run in the rclpy executor thread
    # and emit these; Qt's queued connection delivers them on the GUI thread.
    intent_received = pyqtSignal(Intent)
    robot_msg_received = pyqtSignal(str)

    def __init__(self, node, plugin):
        super().__init__()

        self._node = node
        self._plugin = plugin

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

        new_tab_btn = QPushButton(QIcon.fromTheme('list-add'), '+', self.tabs)
        new_tab_btn.setFlat(True)
        new_tab_btn.setToolTip('New conversation')
        new_tab_btn.clicked.connect(self._on_new_tab_clicked)
        self.tabs.setCornerWidget(new_tab_btn)

        tab_bar = self.tabs.tabBar()
        tab_bar.setContextMenuPolicy(Qt.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self._on_tab_context_menu)

        self.intent_received.connect(self._on_intent_received)
        self.robot_msg_received.connect(self._on_robot_msg_received)

    def _init_ros(self):
        latching_qos = QoSProfile(
            depth=1,
            durability=QoSDurabilityPolicy.RMW_QOS_POLICY_DURABILITY_TRANSIENT_LOCAL)
        self.speaker_list_pub = self._node.create_publisher(
            IdsList, '/humans/voices/tracked', latching_qos)

        self.intents_sub = self._node.create_subscription(
            Intent, '/intents',
            self._on_intent_msg, 1)
        self._action_server = ActionServer(
            self._node, TTS, '/tts_engine/tts', self._say_cb)

    # ---- Pane management -------------------------------------------------

    def _add_pane(self, speaker_id, closable=True):
        pane = ChatPane(self._node, speaker_id, RESOURCE_PATH, parent=self)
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
        menu = QMenu(self)
        rename_action = menu.addAction('Rename...')
        chosen = menu.exec_(tab_bar.mapToGlobal(pos))
        if chosen is rename_action:
            self._rename_tab(index)

    def _on_tab_close_requested(self, index):
        pane = self.tabs.widget(index)
        if pane is None:
            return
        self.tabs.removeTab(index)
        pane.shutdown()
        pane.deleteLater()
        self._publish_speaker_list()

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

    # ---- Routing ---------------------------------------------------------

    # Trampoline so rclpy can introspect the signature; pyqtSignal.emit cannot.
    def _on_intent_msg(self, msg):
        self.intent_received.emit(msg)

    def _on_intent_received(self, msg):
        self._active_pane().display_intent(msg)

    def _on_robot_msg_received(self, text):
        self._active_pane().display_robot_msg(text)

    def _say_cb(self, goal_handle):
        # Process robot response
        txt = goal_handle.request.input
        self.robot_msg_received.emit(txt)

        for word in txt.split():
            feedback = TTS.Feedback()
            feedback.word = word
            goal_handle.publish_feedback(feedback)
            self._node.get_logger().info(f'Robot saying <{word}>...')
            time.sleep(0.3)

        # Action success
        self._node.get_logger().info('Robot done speaking!')
        goal_handle.succeed()
        result = TTS.Result()
        result.error_msg = ''
        return result
