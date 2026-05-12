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
Smoke tests for the standalone chat widgets.

These exercise the widget tree without rclpy, so they can run under the
offscreen Qt platform with no display attached. The QT_QPA_PLATFORM
variable is set by conftest.py before any Qt module is imported.
"""

import sys

import pytest

from python_qt_binding.QtWidgets import QApplication, QLabel

from rqt_chat.chat_widgets import (
    BubbleWidget,
    ChatListWidget,
    ContentWidget,
    IntentWidget,
    ProcessingWidget,
    SenderLabelWidget,
)


class FakeIntent:
    """Stand-in for hri_actions_msgs.msg.Intent so the test has no rclpy dep."""

    def __init__(self, intent, data=''):
        self.intent = intent
        self.data = data


@pytest.fixture(scope='module')
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


@pytest.fixture
def chat_list(qapp):
    widget = ChatListWidget()
    widget.resize(400, 600)
    yield widget
    widget.deleteLater()


def test_resource_path_defaults_to_package_resource_dir(qapp):
    widget = ChatListWidget()
    assert widget.resource_path.name == 'resource'


def test_resource_path_can_be_overridden_per_instance(qapp, tmp_path):
    a = ChatListWidget(resource_path=tmp_path)
    b = ChatListWidget()
    # Per-instance, not class-level: instances must not clobber each other.
    assert a.resource_path == tmp_path
    assert b.resource_path != tmp_path


def test_add_chat_item_appends_a_bubble(chat_list):
    item = chat_list.addChatItem('hello world')
    assert chat_list.count() == 1
    assert isinstance(chat_list.itemWidget(item), BubbleWidget)


def test_chat_item_alignment_and_color_propagate(chat_list):
    item = chat_list.addChatItem('right-aligned', align_right=True, bg_color='#ff00ff')
    bubble = chat_list.itemWidget(item)
    assert bubble.align_right is True
    assert isinstance(bubble.content, ContentWidget)
    assert bubble.content.bg_color == '#ff00ff'


def test_add_intent_item_is_hidden_when_intents_disabled(chat_list):
    chat_list.display_intents = False
    item = chat_list.addIntentItem(FakeIntent('greet', 'hi'))
    assert isinstance(chat_list.itemWidget(item), IntentWidget)
    assert item.isHidden() is True


def test_toggle_intents_shows_and_hides_existing_intent_rows(chat_list):
    chat_list.display_intents = False
    item = chat_list.addIntentItem(FakeIntent('greet'))
    assert item.isHidden() is True
    chat_list.toggle_intents(True)
    assert item.isHidden() is False
    chat_list.toggle_intents(False)
    assert item.isHidden() is True


def test_toggle_intents_does_not_touch_chat_rows(chat_list):
    chat_item = chat_list.addChatItem('visible')
    chat_list.toggle_intents(False)
    assert chat_item.isHidden() is False


def test_processing_item_replaced_when_chat_arrives(chat_list):
    chat_list.addProcessingItem()
    assert chat_list.count() == 1
    chat_list.addChatItem('done')
    # The processing row is removed; only the chat bubble remains.
    assert chat_list.count() == 1
    assert isinstance(chat_list.itemWidget(chat_list.item(0)), BubbleWidget)
    assert chat_list.last_processing_item is None


def test_remove_widget_takes_only_the_matching_row(chat_list):
    a = chat_list.addChatItem('keep')
    chat_list.addProcessingItem()
    assert chat_list.count() == 2
    last_widget = chat_list.itemWidget(chat_list.item(1))
    chat_list.removeWidget(last_widget)
    assert chat_list.count() == 1
    assert chat_list.item(0) is a
    # Calling it with a widget not in the list is a no-op (must not raise).
    detached = ProcessingWidget(chat_list.resource_path)
    chat_list.removeWidget(detached)
    assert chat_list.count() == 1


def test_intent_widget_builds_with_intent_and_data(qapp, tmp_path):
    # tmp_path doesn't contain intent.svg; Qt tolerates a missing icon.
    w = IntentWidget(FakeIntent('order_drink', 'drink=coffee'), tmp_path)
    label_texts = [child.text() for child in w.findChildren(QLabel) if child.text()]
    assert any('order_drink' in t for t in label_texts)
    assert any('drink=coffee' in t for t in label_texts)


def test_intent_widget_omits_data_line_when_empty(qapp, tmp_path):
    w = IntentWidget(FakeIntent('greet', ''), tmp_path)
    label_texts = [child.text() for child in w.findChildren(QLabel) if child.text()]
    assert any('greet' in t for t in label_texts)
    assert not any('Data:' in t for t in label_texts)


def _rows(chat_list):
    return [chat_list.itemWidget(chat_list.item(i))
            for i in range(chat_list.count())]


def test_sender_label_shown_on_first_message(chat_list):
    chat_list.addChatItem('hi', sender='alice', align_right=True)
    rows = _rows(chat_list)
    assert len(rows) == 2
    assert isinstance(rows[0], SenderLabelWidget)
    assert rows[0].sender == 'alice'
    assert rows[0].align_right is True
    assert isinstance(rows[1], BubbleWidget)


def test_sender_label_not_repeated_for_same_sender(chat_list):
    chat_list.addChatItem('hi', sender='alice', align_right=True)
    chat_list.addChatItem('still me', sender='alice', align_right=True)
    rows = _rows(chat_list)
    # One label, two bubbles.
    assert sum(isinstance(r, SenderLabelWidget) for r in rows) == 1
    assert sum(isinstance(r, BubbleWidget) for r in rows) == 2


def test_sender_label_reappears_when_sender_changes(chat_list):
    chat_list.addChatItem('hi', sender='alice', align_right=True)
    chat_list.addChatItem('hello', sender='robot')
    chat_list.addChatItem('ok', sender='alice', align_right=True)
    labels = [r.sender for r in _rows(chat_list) if isinstance(r, SenderLabelWidget)]
    assert labels == ['alice', 'robot', 'alice']


def test_addchatitem_without_sender_does_not_add_label(chat_list):
    # Back-compat: callers that don't pass sender shouldn't get a header row.
    chat_list.addChatItem('plain')
    rows = _rows(chat_list)
    assert len(rows) == 1
    assert isinstance(rows[0], BubbleWidget)
