rqt_chat
========

![rqt_chat screenshot](doc/screenshot.png)

A simple chat plugin for rqt, compatible with ROS4HRI.

## Conversations

Each tab is a separate conversation, scoped to one speaker identity. The
default tab (`anonymous_speaker`) is pinned and cannot be closed; additional
tabs can be created with the `+` corner button. Right-clicking a tab opens a
context menu to rename it or assign it to a group (see below).

User messages typed in a tab are published as `hri_msgs/msg/LiveSpeech` on
`/humans/voices/<speaker_id>/speech`. The full list of currently open
speakers is latched on `/humans/voices/tracked` (`hri_msgs/msg/IdsList`).

## Group-level interactions

Tabs can be assigned to one of four groups (Group A–D) via the right-click
menu, following [REP 155 §Group-level
interactions](https://www.ros.org/reps/rep-0155.html#id8). The selected
group tints the tab and publishes the updated group structure on
`/humans/interactions/groups` (`hri_msgs/msg/Group`), latched, with one
message per group. Dissolving a group (last member moves out) is signalled
by publishing the group with an empty member list.

## Robot speech (Say action)

The plugin exposes a `/tts/say` skill action server
(`communication_skills/action/Say`). Incoming utterances are displayed as
the robot's messages, routed by the action request:

- `group_id` set: the message is shown in every tab assigned to that
  group. A goal targeting an unknown or empty group is **rejected**.
- `person_id` set (and `group_id` empty): the message is shown in the
  matching tab. If no tab matches, a new tab is created for that person.
- both empty: the message is broadcast to every open tab.

Per the Say spec, `group_id` takes precedence over `person_id` when both
are set.
