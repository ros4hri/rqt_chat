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


def test_intent_and_robot_msg_route_to_active_pane(chat_widget):
    from hri_actions_msgs.msg import Intent

    pane = chat_widget._active_pane()
    intent = Intent()
    intent.intent = 'greet'
    intent.data = ''
    chat_widget.intent_received.emit(intent)
    chat_widget.robot_msg_received.emit('hello human')
    assert pane.msgHistory.count() == 2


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
