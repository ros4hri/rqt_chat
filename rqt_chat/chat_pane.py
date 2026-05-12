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
ChatPane: a single-conversation widget for one speaker identity.

Each pane owns its own LiveSpeech publisher on
``/humans/voices/{speaker_id}/speech`` plus the chat history, input field,
send button, and intents-visibility checkbox. The owning ChatWidget is
responsible for routing incoming intents and TTS replies to the active
pane and for keeping the global tracked-speakers list in sync.
"""

from hri_msgs.msg import LiveSpeech
from python_qt_binding import loadUi
from python_qt_binding.QtCore import pyqtSignal, QTimer
from python_qt_binding.QtGui import QIcon
from python_qt_binding.QtWidgets import QWidget

from .chat_widgets import ChatListWidget


SPEECH_TOPIC_TEMPLATE = '/humans/voices/{speaker_id}/speech'

# REP 155 group IDs (lowercased, ROS-friendly).
GROUP_IDS = ('group_a', 'group_b', 'group_c', 'group_d')

# Tab tint per group. None == 'Individual chat' (no tint).
GROUP_COLORS = {
    'group_a': '#e74c3c',
    'group_b': '#2ecc71',
    'group_c': '#f39c12',
    'group_d': '#9b59b6',
}


class ChatPane(QWidget):
    """One conversation, scoped to a single speaker_id."""

    USER_COLOR = '#3498db'
    ROBOT_COLOR = '#373737'
    PEER_COLOR = '#27ae60'

    ROBOT_SENDER = 'robot'

    # Emitted on send so the owning ChatWidget can fan the message out to
    # other panes in the same group.
    user_sent = pyqtSignal(str)

    def __init__(self, node, speaker_id, resource_path, parent=None):
        super().__init__(parent)

        self._node = node
        self._speaker_id = speaker_id
        self._resource_path = resource_path
        self._group_id = None

        self._init_ui()
        self._speech_pub = self._make_speech_publisher(speaker_id)

    @property
    def speaker_id(self):
        return self._speaker_id

    @property
    def group_id(self):
        return self._group_id

    def set_group_id(self, new_group_id):
        if new_group_id is not None and new_group_id not in GROUP_IDS:
            raise ValueError(f'unknown group_id: {new_group_id!r}')
        self._group_id = new_group_id

    def _init_ui(self):
        loadUi(str(self._resource_path / 'chat_pane.ui'), self)

        self.msgHistory = ChatListWidget(self._resource_path)
        self.verticalLayout.insertWidget(0, self.msgHistory)

        self.sendBtn.setIcon(QIcon(str(self._resource_path / 'send-circle.svg')))
        self.userIcon = QIcon(str(self._resource_path / 'face.svg'))
        self.robotIcon = QIcon(str(self._resource_path / 'robot.svg'))

        self.sendBtn.clicked.connect(self.on_send)
        self.userInput.returnPressed.connect(self.on_send)

        self.showIntentsCheckbox.stateChanged.connect(
            self.msgHistory.toggle_intents)
        self.msgHistory.toggle_intents(self.showIntentsCheckbox.isChecked())

    def _make_speech_publisher(self, speaker_id):
        return self._node.create_publisher(
            LiveSpeech, SPEECH_TOPIC_TEMPLATE.format(speaker_id=speaker_id), 10)

    def set_speaker_id(self, new_speaker_id):
        """
        Rename the speaker for this pane.

        Tears down the LiveSpeech publisher (whose topic embeds the name)
        and recreates it on the new topic. The tab-level publisher of the
        global IdsList is the parent's responsibility.
        """
        if new_speaker_id == self._speaker_id:
            return
        self._node.destroy_publisher(self._speech_pub)
        self._speaker_id = new_speaker_id
        self._speech_pub = self._make_speech_publisher(new_speaker_id)

    def shutdown(self):
        """Release ROS resources owned by the pane."""
        self._node.destroy_publisher(self._speech_pub)

    def display_user_msg(self, text):
        self.msgHistory.addChatItem(
            text, sender=self._speaker_id, align_right=True,
            bg_color=self.USER_COLOR, icon=self.userIcon)
        self.msgHistory.scrollToBottom()

    def display_peer_msg(self, text, sender):
        self.msgHistory.addChatItem(
            text, sender=sender, align_right=False, bg_color=self.PEER_COLOR)
        self.msgHistory.scrollToBottom()

    def display_intent(self, msg):
        self.msgHistory.addIntentItem(msg)
        self.msgHistory.scrollToBottom()

    def display_robot_msg(self, text):
        self.msgHistory.addChatItem(
            text, sender=self.ROBOT_SENDER, align_right=False,
            bg_color=self.ROBOT_COLOR, icon=self.robotIcon)
        self.msgHistory.scrollToBottom()

    def on_send(self, flags=None):
        msg = self.userInput.text()
        self.userInput.clear()
        self.userInput.setPlaceholderText('')
        self.userInput.setFocus()

        self.display_user_msg(msg)
        self.user_sent.emit(msg)

        live_speech = LiveSpeech()
        live_speech.final = msg
        live_speech.confidence = 1.0
        # QTimer keeps the GUI responsive while we briefly wait for any
        # subscriber that needs the speaker to be tracked first.
        QTimer.singleShot(500, lambda: self._speech_pub.publish(live_speech))

        self.msgHistory.addProcessingItem()
