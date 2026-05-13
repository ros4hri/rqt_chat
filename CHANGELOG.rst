^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Changelog for package rqt_chat
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

2.0.0 (2026-05-13)
------------------

Major changes:

rqt_chat now supports multiple conversation tabs, each with its own speaker
identity and group affiliation. The UI includes a "+" button to create new
tabs, right-click context menus for renaming and group assignment, and the
ability to close tabs. Incoming messages and intents are routed to the active
tab based on the speaker or group, and the global speaker list is published
according to REP 155 semantics.

Detailed changes:

* Mirror in-group messages across tabs; show sender on speaker change
  When two panes share a group, a message typed in one is now shown in
  the others as a peer message tagged with the sender's speaker_id.
  Chat bubbles gain a small sender header that is only rendered when
  the speaker changes from the previous bubble, so consecutive messages
  from the same sender stay visually grouped.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* update screenshot
* by default, listen for 'say' action on tts/say
  This avoids conflicts with the dialogue manager's /skill/say and clarify the role
* update README
* Wire communication_skills/Say action with person/group routing
  Replaces the tts_msgs/TTS action server at /tts_engine/tts with the
  Say action at /skill/say. Incoming utterances are routed to panes by
  person_id or group_id (group wins, per REP semantics); an unknown
  person_id auto-creates a tab, and a Say goal targeting an
  unknown/empty group is rejected up front so the caller is told rather
  than seeing a silent success.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Right-click on tab → assign to a REP 155 group
  A new radio-style submenu lets each tab be tagged as 'Individual chat'
  or one of four named groups. Selected groups tint the tab and are
  published on /humans/interactions/groups per REP 155 (hri_msgs/Group,
  latched, one message per group, empty members on dissolution).
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Drop the '+' label on the new-tab button; keep the icon only
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Add tests for tab management
  Covers:
  - default tab name and pinned-ness (no close button)
  - intents and TTS replies route to the active pane
  - speaker-id validation: empty, whitespace, leading digit, hyphen,
  duplicate, and the exclude-self-on-rename case
  - switching the active tab updates _active_pane
  - rename retargets the underlying LiveSpeech publisher topic
  - closing a tab removes the pane and updates the speaker list
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Make conversation tabs closable; pin the default tab
  QTabWidget.setTabsClosable(True) shows an 'x' on each tab. tabButton(0)
  is removed for the default 'anonymous_speaker' tab so the user can't
  end up with zero conversations.
  The close handler tears down the underlying ChatPane (which destroys
  its LiveSpeech publisher) before deleteLater, then republishes the
  global speaker list so subscribers see the tab is gone.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Right-click on tab → context menu → Rename
  Wires a custom-context-menu policy on the QTabBar; right-clicking a
  tab opens a menu with a Rename action. Rename reuses the same input
  dialog and validation as the create-tab flow (with exclude=old_name
  so renaming a tab to its current name is treated as identity, not a
  duplicate clash).
  ChatPane.set_speaker_id tears down its LiveSpeech publisher and
  recreates it on the new topic, since /humans/voices/{name}/speech
  embeds the speaker name. After rename, the speaker list is republished
  so tracked-voices subscribers see the new identity.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Add '+' corner button to create new conversation tabs
  A flat QPushButton sits in the top-right corner of the QTabWidget.
  Clicking it opens a QInputDialog asking for the speaker name; on
  accept, a new ChatPane is created and the global speaker list is
  republished.
  Speaker-name validation enforces the ROS topic-name rules (must start
  with a letter, then letters / digits / underscores) and rejects
  duplicates. The validation helper is shared with the upcoming rename
  flow via the *exclude* parameter.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Wrap ChatPane in a QTabWidget
  Replace the single-pane embedding with a QTabWidget. The default
  'anonymous_speaker' tab is created on construction. Routing of incoming
  intents and TTS replies follows the active tab via tabs.currentWidget().
  This commit only adds the tab container; the user-visible "+" button,
  rename, and close affordances come in the next three commits.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Extract ChatPane: per-conversation widget for one speaker
  Pulls the chat list, input, send button, and intent-visibility checkbox
  out of ChatWidget into a self-contained ChatPane that owns its own
  LiveSpeech publisher (one per speaker_id, since the topic embeds the
  name). chat.ui shrinks to an empty container; the per-conversation UI
  moves to the new chat_pane.ui.
  ChatWidget keeps using a single pane for now, so visual behaviour is
  unchanged. The next commit replaces the single pane with a QTabWidget
  that hosts multiple panes.
  Also exposes a public-ish set_speaker_id and shutdown on ChatPane so
  later commits (rename, close-tab) can manage the underlying publisher
  correctly.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Fix all remaining flake8 and pep257 lint issues
  - flake8: reorder imports into the conventional stdlib / third-party
  / first-party groups with a blank line between groups, alphabetise
  within each from-import, and convert all double-quoted string
  literals to single quotes per the project's Q000 style. The
  multi-line stylesheet keeps its triple double-quote (allowed by the
  Q000 rule for multi-line strings).
  - pep257: restructure the multi-line docstrings so the summary line
  starts on the line after the opening quotes (D213).
  - Move QT_QPA_PLATFORM=offscreen into test/conftest.py so the test
  modules don't need a between-imports os.environ.setdefault call,
  which removes the only `noqa: E402` we had.
  ament_flake8, ament_pep257, and ament_copyright now all report
  "No problems found"; all 15 tests pass (3 pre-existing + 12 added).
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* set confidence of speech to 1.0
* Add tests for chat widgets
  - test/test_chat_widgets.py: pure-Qt tests with no rclpy dependency.
  Exercise ChatListWidget add/remove/toggle, per-instance resource_path
  isolation, BubbleWidget alignment/color propagation, and IntentWidget
  rendering with and without data.
  - test/test_chat_widget.py: full ChatWidget construction with a real
  rclpy node, plus a signal-emit smoke test that verifies the GUI-thread
  handlers wire through to msgHistory rows.
  Both run under QT_QPA_PLATFORM=offscreen so they work headless in CI.
  Also fixes an import-order lint warning the QTimer addition introduced.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Split ChatWidget.__init_\_ into _init_ui and _init_ros
  The constructor mixed UI loading, signal wiring, and ROS pub/sub setup
  into one 50-line block. Split into two focused private methods so each
  section is skimmable on its own.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Replace blocking sleep in on_send with QTimer.singleShot
  time.sleep(0.5) on the GUI thread froze the UI for half a second after
  every send. QTimer.singleShot lets the event loop keep running while
  the speech publish is deferred.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Drop dead code, factor add_row helper
  - Remove the unused ChatWidget.font, sendIcon stash, and bgColor
  attributes (and their imports). The QFont was created but never
  attached to a widget; sendIcon was only used to set the button icon
  once, which is now done inline.
  - Simplify BubbleWidget.__init_\_: the "clear existing layout" loop in
  updateLayout was only ever called from __init_\_ on a freshly built
  empty layout, so it never had anything to clear. Inline the layout
  construction.
  - Extract ChatListWidget._add_row to remove the duplicated boilerplate
  across addChatItem/addIntentItem/addProcessingItem and replace the
  magic 50-pixel placeholder height with the widget's own sizeHint().
  All three add paths now schedule a re-measure consistently.
  - addChatItem now clears last_processing_item after removal so the
  reference doesn't dangle.
  - Delete the __main_\_ demo block; task #8 will provide a real test.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Pass resource_path through widget constructors
  Replace the class-level ChatListWidget.resource_path that was mutated at
  instance init (a hidden global) with a per-instance path forwarded into
  IntentWidget and ProcessingWidget. Constructing two ChatListWidgets with
  different resource paths used to clobber each other; now they don't.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Rename ChatListWidget.removeItemWidget to removeWidget
  The old name shadowed QListWidget.removeItemWidget, which has both a
  different signature (takes a QListWidgetItem) and different semantics
  (unsets the widget without removing the item). Anyone reading
  self.removeItemWidget(...) would reasonably assume the Qt method.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Drop the queue+thread shim; emit Qt signals directly from ROS callbacks
  The widget had a queue.Queue + dedicated worker thread that did nothing
  beyond re-emitting messages on a Qt signal. pyqtSignal already marshals
  across threads via Qt's queued connection, so the queue, the thread,
  and the AsyncMsg tagged-union wrapper are redundant.
  Replace with two typed signals (intent_received, robot_msg_received)
  emitted directly from the rclpy subscription/action callbacks. This
  also removes the closeEvent that, in addition to never firing inside
  rqt's plugin lifecycle, would have deadlocked on the blocking
  queue.get() if it ever did.
  A tiny on_intent trampoline remains because rclpy introspects callback
  signatures and can't inspect pyqtSignal.emit (a builtin).
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* Switch chat_widgets.py to python_qt_binding and add license header
  The module was the only one importing PyQt5 directly while the rest of the
  package goes through python_qt_binding. That would break under PySide.
  Also adds the Apache 2.0 header that was missing (so the now-unskipped
  test_copyright check passes), and adds a .gitignore so build artifacts
  don't end up staged.
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
* [minor] remove wrong comment
* Contributors: Séverin Lemaignan

1.4.0 (2025-02-28)
------------------
* [minor] linting
* rewrote rqt_chat to use more advanced widgets + fix the intent display
* Contributors: Séverin Lemaignan

1.3.0 (2024-12-11)
------------------
* code refactoring + hide/show all past intents when ticking the checkbox
* Contributors: Séverin Lemaignan

1.2.0 (2024-12-10)
------------------
* clean up the 'PROCESSING_MSG' logic
* add license headers
* processing item as constant
* avoid overwriting said text
* Contributors: Sara Cooper, Séverin Lemaignan

1.1.0 (2024-12-09)
------------------
* optionally display incoming intents in the chat window
* Merge branch 'add-processing-feedback' into 'main'
  Add processing feedback
  See merge request interaction/rqt_chat!1
* revert back to using communication hub say
* publish expresion if avialable
* add timeout between id pub and speech pub
* add waiting icon
* Contributors: Sara Cooper, Séverin Lemaignan

1.0.1 (2024-11-05)
------------------
* fix linting issues
* add Apache 2 LICENSE + CONTRIBUTING.md
* fix race issue + publish word feedback
* Contributors: Séverin Lemaignan

1.0.0 (2024-10-08)
------------------
* return a TTS Result in the /say action callback
* add minimal readme
* refine UI
* initial chat plugin implementation
  - send msg to anonymous_speaker/speech and expose a /tts_engine/tts action server
* Contributors: Séverin Lemaignan
