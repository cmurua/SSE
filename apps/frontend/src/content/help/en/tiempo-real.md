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
  controls, the **chart** and the **instant value** of each chosen variable.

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
  shows the **last 5 minutes** and moves forward with each sample (the
  reactor sends one per second). With two variables, each has its own
  vertical axis: A on the left and B on the right.
- **`Variable vs. variable`**: one variable as a function of the other, A on
  the horizontal axis (X) and B on the vertical axis (Y). For example, power
  as a function of a control rod position. It needs 2 variables: with only
  one, the option is disabled.

![Chart in variable vs. variable mode](../img/tiempo-real-xy-en.png)

The chart is built from the samples that arrive **from the moment the
screen opens** (or the variable is chosen): at first it is almost empty and
it fills up until it covers the 5 minutes. What happened before is not
shown; to see the operation from its start, open it in History once it
ends.

Changing the mode does not interrupt the data. If you were in
`Variable vs. variable` and remove a variable, the chart switches to
`Variable vs. time`; when you choose another one, it goes back to the
previous mode on its own.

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
and the 5 minutes shown. The file name includes them too, for example:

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
