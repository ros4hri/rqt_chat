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
Construction smoke test for ChatWidget.

This wires up a real rclpy node so the publishers, subscriptions, and the
action server actually get created. The point is to catch breakage at the
ROS-integration boundary that the pure-Qt tests in test_chat_widgets.py
can't see. QT_QPA_PLATFORM is set by conftest.py before Qt is imported.
"""

import sys

import pytest

from python_qt_binding.QtWidgets import QApplication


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


def test_chat_widget_builds_and_emits_intents(qapp, ros_node):
    from hri_actions_msgs.msg import Intent

    from rqt_chat.chat_widget import ChatWidget

    widget = ChatWidget(ros_node, _FakePlugin())
    try:
        # The two cross-thread signals exist and are connected.
        assert widget.intent_received is not None
        assert widget.robot_msg_received is not None

        # A default pane exists with an empty history.
        pane = widget._active_pane()
        assert pane is not None
        assert pane.msgHistory.count() == 0

        # Emitting on the GUI thread runs handlers synchronously
        # (DirectConnection); the row lands in the active pane.
        intent = Intent()
        intent.intent = 'greet'
        intent.data = ''
        widget.intent_received.emit(intent)
        widget.robot_msg_received.emit('hello human')
        assert pane.msgHistory.count() == 2
    finally:
        widget.deleteLater()
