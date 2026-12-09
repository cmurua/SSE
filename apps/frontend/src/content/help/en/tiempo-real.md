<!-- English version of es/tiempo-real.md (task 7.5). Spanish is the
     reference: change it first and then bring the change here. -->

# Real Time

The **Real Time** screen shows the reactor variables live during an
operation. It is only available while the reactor is operating (indicator
**OPERATING**); in any other state it shows a notice (see "End of the
operation", below).

![Real Time screen with two variables chosen](../img/tiempo-real-pantalla-en.png)

The screen has, from top to bottom:

- on the left, the **variable selector**;
- on the right, the **operation strip**, the **core panel**, the chart
  controls, the **chart**, the **scroll bar** and the **instant value** of
  each chosen variable.

## Operation strip

Above the chart you see the data of the operation in progress: its
identifier (`Operation`), the `Start` time, the `Duration` and the time of
the `Last sample` received.

The `Data` box tells whether what you see is up to date:

- **Live**: samples arrive normally.
- **Out of date**: more than 5 seconds without new samples. Below it shows
  how long ago the last one arrived.
- **Connecting...**: the system is connecting (or reconnecting) to the
  server. It retries on its own.
- **Waiting for data...**: there is a connection, but no sample has arrived
  yet.
- **No variables**: no variable is chosen.

## Choosing variables

The selector lists the reactor's **34 variables**, grouped by subsystem
(startup and power range channels, protection, area monitors, moderator
circuit, control rods and operation supervision). Each variable shows its
name, its identifier and its range; those that are a **setpoint** (a fixed
threshold, not a measurement) say so.

- Click a variable to choose it, and again to remove it.
- `Search variable...` filters the list by name, identifier or group. The
  Spanish names also work: "potencia" finds `Power`.
- You can plot **up to 2 variables at a time**. Once there are 2, the rest
  are disabled: remove one to choose another.
- The chosen ones appear at the top, under `Selected`, marked **A** and
  **B** with their colour in the chart. The **×** next to each one removes
  it.

When the screen opens, `Power` is already chosen.

## Chart modes

Above the chart you choose the mode:

- **`Variable vs. time`**: how each variable changes over time. The chart
  shows the last minutes or seconds, depending on the chosen window (see
  "Window and scrolling", below), and moves forward with each sample (the
  reactor sends one per second). With two variables, each has its own
  vertical axis: A on the left and B on the right.
- **`Variable vs. variable`**: one variable as a function of the other, A on
  the horizontal axis (X) and B on the vertical axis (Y). For example, power
  as a function of a control rod position. It needs 2 variables: with only
  one, the option is disabled.

![Chart in variable vs. variable mode](../img/tiempo-real-xy-en.png)

The chart is built from the samples that arrive **from the moment the
screen opens** (or the variable is chosen): at first it is almost empty and
it fills up until it covers the chosen window. The system keeps the **last
5 minutes**; what happened before is not shown. To see the operation from
its start, open it in History once it ends.

Changing the mode does not interrupt the data. If you were in
`Variable vs. variable` and remove a variable, the chart switches to
`Variable vs. time`; when you choose another one, it goes back to the
previous mode on its own.

## Window and scrolling

### Visible window

Next to the mode, `Last` chooses how much time the chart shows: **10 s**,
**30 s**, **1 min**, **2 min** or **5 min**. When the screen opens it is 5
minutes. A short window shows the detail of the last seconds; a long one,
the trend.

The window is kept when you change the variables or the mode. In
`Variable vs. variable` only the pairs within the window are drawn. The
minimum, average and maximum of the instant value are still those of the
last 5 minutes, whatever the window.

### Scroll bar

Below the chart, the bar runs through the 5 stored minutes of the chosen
variables. At its ends you see the time of the oldest and of the newest
sample, and the handle is the window being shown.

- Drag the handle to the left to see an earlier moment, or click on the bar
  to move the handle there.
- With the keyboard, with the handle focused: ← and ↓ move it back a tenth
  of the window, and → and ↑ forward; Page Down goes back a whole window and
  Page Up forward one; Home takes it to the oldest data and End goes back to
  live.

With the 5-minute window, or while the stored data does not exceed the
window (in the first seconds), there is nothing to scroll through and the
bar looks disabled.

When you move the bar back, the view **pauses**: the chart stays still even
though samples keep arriving, and the title says up to what time is being
shown, for example `Showing up to 10:42:42`. Data reception does not stop:
the operation strip, the core panel and the instant value keep showing the
latest data. If the stretch being shown is no longer stored (because 5
minutes have passed), the view shifts just enough to stay within the stored
data.

![Chart with the view paused, the "Showing up to" title and the Live control in grey](../img/tiempo-real-detenido-en.png)

Changing the window while paused keeps the time shown up to. Changing the
mode keeps it too; changing the variables, instead, goes back to live,
because nothing is stored for the new variables.

### Back to live

To the right of the bar there is the **● Live** control:

- with a **green**, pulsing dot, the chart follows the new data;
- with a **grey** dot, the view is paused. Click it to go back to live with
  the same window (hovering over it shows `Back to live`).

You can also go back to live by taking the handle to the right end, or with
End.

This control tells whether the **chart** follows the new data. Do not mix it
up with the `Live` in the `Data` box of the operation strip, which tells
whether **samples are arriving**: with the view paused, data keeps arriving
and the strip still says `Live`.

## Marking a point

To read the exact value of a point, click on the chart: the sample closest
to the click is marked, on either of the two curves, with a circle and a
label that shows:

- in `Variable vs. time`: the variable, the time of the sample and its value
  with the unit. A vertical line marks the moment;
- in `Variable vs. variable`: "B as a function of A", the value of each one
  and the time.

![Chart with a marked point and its label](../img/tiempo-real-punto-en.png)

- A click somewhere else moves the point; a click on the point, or Esc,
  clears it.
- With the chart focused (after a click, or with Tab), the ← and → arrows
  go to the previous or next sample on the same curve. With no point
  marked, ← marks the last sample and → the first.

Marking a point does not pause the chart: the point stays on its sample and
moves along with the live data. It is cleared when it leaves the window
being shown and when you change the variables, the mode or the operation.
To study a moment calmly, pause the view first with the scroll bar.

## Instant value

Below the chart there is a card for each chosen variable, with:

- its **instant value**: the one from the last sample received, with its
  unit;
- the **minimum**, the **average** and the **maximum** over the last 5
  minutes.

If a variable had no data in the last sample, the previous value is shown
with a note saying it is not from the last sample.

## Core panel

The **Reactor core** panel always shows, without having to choose them, the
position of the **4 control rods** and the **moderator level** in the core:

![Core panel with the control rods and the moderator level](../img/tiempo-real-panel-nucleo-en.png)

- Each rod is a vertical channel that fills up according to its position,
  from 0 % (bottom) to 100 % (top), with the value as a number. The colour
  changes with the position. A grey rod has no data in the last sample.
- The tank shows the moderator level, in %, with its state: **Nominal**
  (95 % or more), **Low** (between 80 % and 95 %) or **Critical** (below
  80 %).

## Exporting the chart

The `Export PNG` button downloads an image of the chart exactly as it looks
at that moment. The image includes the operation identifier, the variables
and the stretch shown: the chosen window or, with the view paused, the
stretch being shown. If there is a marked point, the image includes it with
its label. The file name also states the operation, the variables and the
stretch, for example:

`SSE_OP-2025-001_POTM4-POSBC1_00h10m00s-00h15m00s.png`

where times are measured from the start of the operation. The button is
disabled while the chart has no data.

In Real Time only the image can be exported. To get the data in a
spreadsheet, open the operation in History once it has ended.

## End of the operation

When the operation ends (the reactor leaves OPERATION mode or a SCRAM
occurs), the screen stops updating and shows **"Real Time not available"**,
with no need to reload. The operation is saved and shows up in History right
away; the `Go to History` button takes you to the list.

![Real Time not available notice with the reactor stopped](../img/tiempo-real-no-disponible-en.png)

If the reactor starts operating again, the screen enables itself with the
new operation and keeps the variables you had chosen. The chart starts from
zero.

If the system loses the connection (indicator **NO CONNECTION**), the screen
shows **"The reactor state cannot be confirmed"**, with the reason. This
does not mean the operation has ended: the system retries on its own and
shows the data again once the connection is back.
