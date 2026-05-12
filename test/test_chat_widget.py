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

"""
Construction and tab-management tests for ChatWidget.

This wires up a real rclpy node so the publishers, subscriptions, and
the action server actually get created. The point is to catch breakage
at the ROS-integration boundary that the pure-Qt tests in
test_chat_widgets.py can't see. QT_QPA_PLATFORM is set by conftest.py
before Qt is imported.
"""

import sys

import pytest

from python_qt_binding.QtWidgets import QApplication, QTabBar


@pytest.fixture(scope='module')
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def ros_node():
    rclpy = pytest.importorskip('rclpy')
    rclpy.init()
    node = rclpy.create_node('rqt_chat_test')
    yield node
    node.destroy_node()
    rclpy.shutdown()


class _FakePlugin:
    pass


@pytest.fixture
def chat_widget(qapp, ros_node):
    from rqt_chat.chat_widget import ChatWidget
    widget = ChatWidget(ros_node, _FakePlugin())
    yield widget
    widget.deleteLater()


def _close_button_for(tab_bar, index):
    return (tab_bar.tabButton(index, QTabBar.RightSide)
            or tab_bar.tabButton(index, QTabBar.LeftSide))


def test_chat_widget_builds_with_default_tab(chat_widget):
    assert chat_widget.tabs.count() == 1
    pane = chat_widget._active_pane()
    assert pane.speaker_id == 'anonymous_speaker'
    assert pane.msgHistory.count() == 0


def test_intent_routes_to_active_pane(chat_widget):
    from hri_actions_msgs.msg import Intent

    pane = chat_widget._active_pane()
    intent = Intent()
    intent.intent = 'greet'
    intent.data = ''
    chat_widget.intent_received.emit(intent)
    assert pane.msgHistory.count() == 1


def test_default_tab_has_no_close_button(chat_widget):
    assert _close_button_for(chat_widget.tabs.tabBar(), 0) is None


def test_added_tabs_are_closable(chat_widget):
    chat_widget._add_pane('alice')
    assert _close_button_for(chat_widget.tabs.tabBar(), 1) is not None


def test_validate_speaker_id_rejects_invalid_names(chat_widget):
    assert chat_widget._validate_speaker_id('') is not None
    assert chat_widget._validate_speaker_id('has space') is not None
    assert chat_widget._validate_speaker_id('1starts_with_digit') is not None
    assert chat_widget._validate_speaker_id('hyphen-name') is not None


def test_validate_speaker_id_accepts_valid_name(chat_widget):
    assert chat_widget._validate_speaker_id('alice_42') is None


def test_validate_speaker_id_rejects_duplicate(chat_widget):
    err = chat_widget._validate_speaker_id('anonymous_speaker')
    assert err is not None and 'already exists' in err


def test_validate_speaker_id_exclude_allows_self_rename(chat_widget):
    # Renaming a tab to its own name is fine: it's a no-op, not a clash.
    err = chat_widget._validate_speaker_id(
        'anonymous_speaker', exclude='anonymous_speaker')
    assert err is None


def test_active_pane_follows_current_tab(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget.tabs.setCurrentIndex(1)
    assert chat_widget._active_pane().speaker_id == 'alice'
    chat_widget.tabs.setCurrentIndex(2)
    assert chat_widget._active_pane().speaker_id == 'bob'


def test_rename_tab_retargets_speech_publisher(chat_widget):
    chat_widget._add_pane('alice')
    pane = chat_widget._active_pane()
    assert pane._speech_pub.topic_name == '/humans/voices/alice/speech'
    pane.set_speaker_id('alice2')
    chat_widget.tabs.setTabText(chat_widget.tabs.currentIndex(), 'alice2')
    assert pane._speech_pub.topic_name == '/humans/voices/alice2/speech'
    assert pane.speaker_id == 'alice2'
    assert chat_widget.tabs.tabText(chat_widget.tabs.currentIndex()) == 'alice2'


def test_close_tab_removes_pane(chat_widget):
    chat_widget._add_pane('alice')
    assert chat_widget.tabs.count() == 2
    chat_widget._on_tab_close_requested(1)
    assert chat_widget.tabs.count() == 1
    assert {p.speaker_id for p in chat_widget._all_panes()} == {'anonymous_speaker'}


def test_speaker_list_reflects_open_tabs(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    assert {p.speaker_id for p in chat_widget._all_panes()} == {
        'anonymous_speaker', 'alice', 'bob'}
    chat_widget._on_tab_close_requested(1)  # close alice
    assert {p.speaker_id for p in chat_widget._all_panes()} == {
        'anonymous_speaker', 'bob'}


# ---- Groups --------------------------------------------------------------
#
# Most of these inspect ChatWidget's in-memory state (the source of truth that
# decides what to publish). One end-to-end test additionally subscribes to the
# topic to confirm the actual ROS publication wiring works.


def test_set_pane_group_updates_state_and_tab_tint(chat_widget):
    from python_qt_binding.QtGui import QColor

    chat_widget._set_pane_group(0, 'group_a')
    pane = chat_widget._active_pane()
    assert pane.group_id == 'group_a'
    color = chat_widget.tabs.tabBar().tabTextColor(0)
    assert color == QColor('#e74c3c')
    assert not chat_widget.tabs.tabBar().tabIcon(0).isNull()


def test_clearing_group_resets_tab_tint(chat_widget):
    chat_widget._set_pane_group(0, 'group_b')
    chat_widget._set_pane_group(0, None)
    assert chat_widget._active_pane().group_id is None
    # Invalid QColor == "use the default text color".
    assert not chat_widget.tabs.tabBar().tabTextColor(0).isValid()
    assert chat_widget.tabs.tabBar().tabIcon(0).isNull()


def test_current_groups_aggregates_members(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget._set_pane_group(0, 'group_a')  # anonymous_speaker
    chat_widget._set_pane_group(1, 'group_a')  # alice
    chat_widget._set_pane_group(2, 'group_b')  # bob
    groups = chat_widget._current_groups()
    assert groups['group_a'] == ['alice', 'anonymous_speaker']
    assert groups['group_b'] == ['bob']
    assert groups['group_c'] == []
    assert groups['group_d'] == []


def test_set_pane_group_updates_last_published(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    assert chat_widget._last_published_groups['group_a'] == ['alice']


def test_clearing_group_publishes_empty(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    chat_widget._set_pane_group(1, None)
    # Dissolution: the group's last published state is now empty.
    assert chat_widget._last_published_groups['group_a'] == []


def test_publish_groups_dedupes_unchanged(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    snapshot = dict(chat_widget._last_published_groups)
    # Re-publishing without state change should not touch the state mirror.
    chat_widget._publish_groups()
    assert chat_widget._last_published_groups == snapshot


def test_rename_propagates_to_group(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    pane = chat_widget._active_pane()
    pane.set_speaker_id('alice2')
    chat_widget._publish_groups()
    assert chat_widget._last_published_groups['group_a'] == ['alice2']


def test_close_tab_removes_from_group(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    chat_widget._on_tab_close_requested(1)
    assert chat_widget._last_published_groups['group_a'] == []


def test_set_group_id_rejects_unknown(chat_widget):
    import pytest
    pane = chat_widget._active_pane()
    with pytest.raises(ValueError):
        pane.set_group_id('group_e')


# ---- Say routing ---------------------------------------------------------


def _msg_count(pane):
    from rqt_chat.chat_widgets import BubbleWidget
    history = pane.msgHistory
    return sum(
        isinstance(history.itemWidget(history.item(i)), BubbleWidget)
        for i in range(history.count()))


def test_say_routes_to_matching_person(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget.say_received.emit('hi alice', 'alice', '')
    panes = {p.speaker_id: p for p in chat_widget._all_panes()}
    assert _msg_count(panes['alice']) == 1
    assert _msg_count(panes['bob']) == 0
    assert _msg_count(panes['anonymous_speaker']) == 0


def test_say_creates_pane_for_unknown_person(chat_widget):
    before = {p.speaker_id for p in chat_widget._all_panes()}
    chat_widget.say_received.emit('hello carol', 'carol', '')
    after = {p.speaker_id for p in chat_widget._all_panes()}
    assert 'carol' in after - before
    new_pane = next(p for p in chat_widget._all_panes() if p.speaker_id == 'carol')
    assert _msg_count(new_pane) == 1


def test_say_drops_invalid_person_id(chat_widget):
    chat_widget.say_received.emit('hi', 'bad name with spaces', '')
    assert {p.speaker_id for p in chat_widget._all_panes()} == {'anonymous_speaker'}
    assert _msg_count(chat_widget._active_pane()) == 0


def test_say_broadcasts_within_group(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget._add_pane('carol')
    chat_widget._set_pane_group(1, 'group_a')  # alice
    chat_widget._set_pane_group(2, 'group_a')  # bob
    # carol stays Individual
    chat_widget.say_received.emit('team!', '', 'group_a')
    panes = {p.speaker_id: p for p in chat_widget._all_panes()}
    assert _msg_count(panes['alice']) == 1
    assert _msg_count(panes['bob']) == 1
    assert _msg_count(panes['carol']) == 0
    assert _msg_count(panes['anonymous_speaker']) == 0


def test_say_group_takes_precedence_over_person(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget._set_pane_group(1, 'group_a')  # alice
    # group_id set, person_id also set: group wins.
    chat_widget.say_received.emit('hi', 'bob', 'group_a')
    panes = {p.speaker_id: p for p in chat_widget._all_panes()}
    assert _msg_count(panes['alice']) == 1
    assert _msg_count(panes['bob']) == 0


def test_say_rejects_unknown_group(chat_widget):
    from communication_skills.action import Say
    from rclpy.action import GoalResponse

    chat_widget._add_pane('alice')
    # group_b has no members.
    req = Say.Goal()
    req.group_id = 'group_b'
    assert chat_widget._goal_cb(req) == GoalResponse.REJECT

    # Bogus group name.
    req.group_id = 'group_z'
    assert chat_widget._goal_cb(req) == GoalResponse.REJECT


def test_say_accepts_populated_group(chat_widget):
    from communication_skills.action import Say
    from rclpy.action import GoalResponse

    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')
    req = Say.Goal()
    req.group_id = 'group_a'
    assert chat_widget._goal_cb(req) == GoalResponse.ACCEPT


def test_say_accepts_when_no_group_targeted(chat_widget):
    from communication_skills.action import Say
    from rclpy.action import GoalResponse

    req = Say.Goal()
    req.person_id = 'someone'
    assert chat_widget._goal_cb(req) == GoalResponse.ACCEPT
    req2 = Say.Goal()
    assert chat_widget._goal_cb(req2) == GoalResponse.ACCEPT


def test_say_broadcasts_when_both_fields_empty(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget.say_received.emit('hello everyone', '', '')
    for pane in chat_widget._all_panes():
        assert _msg_count(pane) == 1


# ---- In-group fan-out ----------------------------------------------------


def _peer_bubbles(pane):
    """Return text of bubbles whose preceding sender header isn't 'you' or 'robot'."""
    from rqt_chat.chat_widgets import BubbleWidget, SenderLabelWidget
    bubbles = []
    last_sender = None
    for i in range(pane.msgHistory.count()):
        w = pane.msgHistory.itemWidget(pane.msgHistory.item(i))
        if isinstance(w, SenderLabelWidget):
            last_sender = w.sender
        elif isinstance(w, BubbleWidget):
            bubbles.append((last_sender, w.content.text))
    return bubbles


def test_message_fans_out_within_group(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget._set_pane_group(1, 'group_a')  # alice
    chat_widget._set_pane_group(2, 'group_a')  # bob

    alice = next(p for p in chat_widget._all_panes() if p.speaker_id == 'alice')
    bob = next(p for p in chat_widget._all_panes() if p.speaker_id == 'bob')
    alice.user_sent.emit('hello team')

    # Bob's pane received the message tagged as coming from alice.
    assert ('alice', 'hello team') in _peer_bubbles(bob)
    # The sender pane is unchanged by the fan-out (its own bubble was added
    # locally in display_user_msg before the signal fires).
    assert ('alice', 'hello team') not in _peer_bubbles(alice)


def test_no_fanout_when_pane_is_not_in_group(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    # Neither is in a group.
    alice = next(p for p in chat_widget._all_panes() if p.speaker_id == 'alice')
    bob = next(p for p in chat_widget._all_panes() if p.speaker_id == 'bob')
    alice.user_sent.emit('private')
    assert bob.msgHistory.count() == 0


def test_no_fanout_across_different_groups(chat_widget):
    chat_widget._add_pane('alice')
    chat_widget._add_pane('bob')
    chat_widget._set_pane_group(1, 'group_a')  # alice
    chat_widget._set_pane_group(2, 'group_b')  # bob, different group
    alice = next(p for p in chat_widget._all_panes() if p.speaker_id == 'alice')
    bob = next(p for p in chat_widget._all_panes() if p.speaker_id == 'bob')
    alice.user_sent.emit('only group_a')
    assert bob.msgHistory.count() == 0


def test_publishes_group_to_ros_topic(chat_widget, ros_node):
    """End-to-end: subscribe first, then assign group, confirm message lands."""
    import time
    import rclpy
    from hri_msgs.msg import Group
    from rclpy.qos import QoSDurabilityPolicy, QoSProfile

    received = []
    qos = QoSProfile(
        depth=8,
        durability=QoSDurabilityPolicy.RMW_QOS_POLICY_DURABILITY_TRANSIENT_LOCAL)
    sub = ros_node.create_subscription(
        Group, '/humans/interactions/groups',
        lambda m: received.append((m.group_id, list(m.members))), qos)

    chat_widget._add_pane('alice')
    chat_widget._set_pane_group(1, 'group_a')

    end = time.monotonic() + 1.0
    while time.monotonic() < end and ('group_a', ['alice']) not in received:
        rclpy.spin_once(ros_node, timeout_sec=0.05)
    ros_node.destroy_subscription(sub)

    assert ('group_a', ['alice']) in received
