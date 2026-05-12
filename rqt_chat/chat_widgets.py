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

from python_qt_binding.QtCore import pyqtSignal, QRectF, QSize, Qt, QTimer
from python_qt_binding.QtGui import QColor, QFont, QIcon, QMovie, QPainter, QPainterPath
from python_qt_binding.QtWidgets import QHBoxLayout, QLabel, QListWidget, \
    QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget


class ContentWidget(QWidget):
    def __init__(self, text, bg_color='#ffffff', parent=None):
        super().__init__(parent)
        self.text = text
        self.bg_color = bg_color
        self.setAttribute(Qt.WA_TranslucentBackground)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)

        self.label = QLabel(self.text)
        self.label.setStyleSheet(
            'color: white; background-color: transparent;')
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        font = QFont()
        font.setPointSize(10)
        self.label.setFont(font)

        layout.addWidget(self.label)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), 10, 10)
        painter.fillPath(path, QColor(self.bg_color))


class SenderLabelWidget(QWidget):
    """Tiny header row showing who sent the next bubble."""

    def __init__(self, sender, align_right=False, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.sender = sender
        self.align_right = align_right

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 2, 14, 0)

        label = QLabel(sender)
        font = QFont()
        font.setPointSize(8)
        label.setFont(font)
        label.setStyleSheet('color: #7f8c8d; background-color: transparent;')

        if align_right:
            layout.addStretch(1)
            layout.addWidget(label)
        else:
            layout.addWidget(label)
            layout.addStretch(1)

    def updateContentWidth(self):
        pass


class BubbleWidget(QWidget):
    def __init__(self, text, align_right=False, bg_color='#ffffff', width_percent=70, parent=None):
        super().__init__(parent)
        self.text = text
        self.align_right = align_right
        self.width_percent = width_percent

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.content = ContentWidget(text, bg_color)

        if align_right:
            layout.addStretch(1)
            layout.addWidget(self.content)
        else:
            layout.addWidget(self.content)
            layout.addStretch(1)

    def updateContentWidth(self):
        width = int(self.width() * (self.width_percent / 100))
        self.content.setFixedWidth(width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.updateContentWidth()


class IntentWidget(QWidget):

    def __init__(self, msg, resource_path, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        text = f'Intent: [{msg.intent}]'

        if msg.data:
            text += f'\nData: {msg.data}'

        label = QLabel(text)
        # use a monospaced font
        font = QFont()
        font.setFamily('monospace')
        font.setPointSize(10)
        label.setFont(font)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        icon = QIcon(str(resource_path / 'intent.svg'))

        icon_label = QLabel()
        icon_label.setPixmap(icon.pixmap(24, 24))
        icon_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        layout.addWidget(icon_label)
        layout.addWidget(label, 1)
        self.setLayout(layout)

    def updateContentWidth(self):
        pass


class ProcessingWidget(QWidget):

    remove_requested = pyqtSignal(object)

    def __init__(self, resource_path, parent=None, duration=5000):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.duration = duration

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignCenter)

        self.spinner = QLabel()
        self.spinner.setAlignment(Qt.AlignCenter)
        self.spinner.setStyleSheet('background-color: transparent;')

        self.movie = QMovie(str(resource_path / 'spinner.gif'))
        self.movie.setScaledSize(QSize(60, 40))  # Adjust size as needed
        self.spinner.setMovie(self.movie)
        self.movie.start()

        layout.addWidget(self.spinner)

        # Set up auto-destruct timer
        self.destruct_timer = QTimer(self)
        self.destruct_timer.timeout.connect(self.remove_from_list)
        self.destruct_timer.setSingleShot(True)
        self.destruct_timer.start(self.duration)

    def remove_from_list(self):
        self.movie.stop()
        self.remove_requested.emit(self)

    def updateContentWidth(self):
        pass


class ChatListWidget(QListWidget):

    DEFAULT_RESOURCE_PATH = Path(__file__).parent / 'resource'

    def __init__(self, resource_path=None, parent=None):
        super().__init__(parent)

        self.resource_path = Path(resource_path) if resource_path \
            else self.DEFAULT_RESOURCE_PATH

        self.setSpacing(5)
        self.setStyleSheet("""
            QListWidget {
                background-color: white;
                outline: none;
                border: none;
            }
            QListWidget::item {
                background-color: transparent;
            }
            QListWidget::item:selected {
                background-color: transparent;
            }
        """)

        self.display_intents = False
        self.last_processing_item = None
        self._last_sender = None

        # Set up resize handling
        self.resizeTimer = QTimer(self)
        self.resizeTimer.setSingleShot(True)
        self.resizeTimer.timeout.connect(self.updateItemSizes)
        self.viewport().installEventFilter(self)

    def toggle_intents(self, visible: bool):
        for i in range(self.count()):
            item = self.item(i)
            widget = self.itemWidget(item)
            if widget and isinstance(widget, IntentWidget):
                item.setHidden(not visible)

    def _add_row(self, widget, hidden=False):
        item = QListWidgetItem(self)
        item.setSizeHint(QSize(self.viewport().width(), widget.sizeHint().height()))
        item.setHidden(hidden)
        self.addItem(item)
        self.setItemWidget(item, widget)
        # Re-measure once Qt has laid the widget out.
        QTimer.singleShot(10, self.updateItemSizes)
        return item

    def addChatItem(self, text, sender=None, align_right=False,
                    bg_color='#3498db', icon=None):
        if self.last_processing_item:
            self.removeWidget(self.last_processing_item)
            self.last_processing_item = None
        # Only show the sender header when the speaker actually changes —
        # consecutive bubbles from the same sender stay visually grouped.
        if sender is not None and sender != self._last_sender:
            self._add_row(SenderLabelWidget(sender, align_right=align_right))
            self._last_sender = sender
        return self._add_row(BubbleWidget(text, align_right, bg_color))

    def addIntentItem(self, msg):
        return self._add_row(
            IntentWidget(msg, self.resource_path), hidden=not self.display_intents)

    def addProcessingItem(self):
        processing = ProcessingWidget(self.resource_path)
        processing.remove_requested.connect(self.removeWidget)
        self.last_processing_item = processing
        return self._add_row(processing)

    def removeWidget(self, widget: QWidget):
        """
        Remove the QListWidgetItem hosting *widget* from the list.

        Distinct from QListWidget.removeItemWidget, which only unsets the
        widget but leaves the item in place.
        """
        for i in range(self.count()):
            if self.itemWidget(self.item(i)) is widget:
                self.takeItem(i)
                break

    def updateItemSizes(self):
        width = self.viewport().width()
        for i in range(self.count()):
            item = self.item(i)
            widget = self.itemWidget(item)
            if widget:
                widget.updateContentWidth()
                item.setSizeHint(QSize(width, widget.sizeHint().height()))

    def eventFilter(self, obj, event):
        if obj is self.viewport() and event.type() == event.Resize:
            self.resizeTimer.start(50)
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resizeTimer.start(50)
