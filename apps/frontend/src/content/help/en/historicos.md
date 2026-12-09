<!-- English version of es/historicos.md (task 7.5). Spanish is the
     reference: change it first and then bring the change here. -->

# History

**History** is where past reactor operations are reviewed: they can be gone
through sample by sample, played back like a video and exported as an image
or a spreadsheet.

Only **finished operations** appear. The operation in progress is followed in
Real Time and enters the list as soon as it ends.

## Operation list

![Operation list with the search criteria panel](../img/historicos-listado-en.png)

The list shows the most recent operations first, 20 per page. For each
operation you see:

- `ID`: its identifier, for example `OP-2025-001`;
- `Operation`: its name;
- `Date`: the day, the start time and the duration;
- `Operator`: who carried it out;
- `Samples`: how many samples were recorded (one per second).

The `Go to operation` button opens its detail. The arrows and numbers at the
bottom change the page.

## Search criteria

In the `Search criteria` panel you can filter by:

- **`From` and `To`**: the day the operation started. Both days are
  included. You can fill in just one: only `From` shows the operations from
  that day on, and only `To`, the earlier ones. `From` cannot be after `To`,
  and neither can be later than today.
- **`ID or name`**: shows the operations whose identifier or name contains
  the text typed, regardless of upper or lower case. For example, `2025`
  finds all of 2025.

Filters are applied with `Apply filters` (or Enter) and removed with
`Clear`. If no operation matches, the list says so.

Filters and page are kept in the page address. This way the browser's Back
button returns to the previous search, and the link of a search can be
saved or shared.

## Operation detail

The detail shows the operation data at the top: name, operator, duration,
number of samples and any notes left by the operator. `Back to the list`
returns to the list with the same filters and on the same page.

![Detail of a past operation](../img/historicos-detalle-en.png)

Below is the same viewer as in Real Time (see the Real Time section):

- the **variable selector**, with up to 2 variables at a time;
- the **`Variable vs. time`** and **`Variable vs. variable`** modes;
- the **core panel**, with the control rods and the moderator level;
- the **instant value** of each chosen variable;
- the **marked point**, to read the value of a sample (see "Marking a
  point", below).

The visible window and the scroll bar are only in Real Time: here the
stretch shown is the analysis window.

The difference is that here the core panel and the instant values show the
moment where the playback **cursor** is, and the minimum, average and
maximum are computed over the whole analysis window.

When an operation opens, the analysis window is the whole operation and the
cursor is at the end: you see the complete operation.

## Analysis window

The **analysis window** is the part of the operation under study. The
chart, the statistics and the export always refer to it.

![Analysis window and playback controls](../img/historicos-ventana-en.png)

To choose the part:

- type the `Start (min)` and `End (min)`, in minutes from the start of the
  operation (decimals are allowed, for short operations). What you type
  applies when you leave the field or press Enter; Escape discards it;
- or drag the two handles of the `Range` bar. They also move with the
  keyboard arrows.

The header of the box summarises the chosen window: from and to which
minute it goes, how long it lasts and how many samples it has.

In long windows (more than about 2000 samples), the chart shows **averages**
of several seconds instead of every sample, so that it draws fast. The
statistics say so ("from N s averages"). Making the window smaller shows
every sample again. The table export always includes every sample.

## Playback

The operation can be played back **like a video**: the chart is drawn from
the start of the window up to the cursor, and the core panel and the
instant values follow the cursor.

- **Play / Pause** (the round ▶ button): starts or stops playback. If the
  cursor is at the end of the window, it starts from the beginning.
- `Restart`: takes the cursor to the start of the window, paused.
- **Speed**: how many seconds of the operation go by for each real second.
  The options are **1×** (real time), **10×**, **60×** (one minute of
  operation per second, the initial speed) and **600×** (ten minutes per
  second).
- **Cursor bar**: drag it to go to any moment, even during playback. Next to
  it you see the cursor position.

Playback stops when it reaches the end of the window.

## Marking a point

As in Real Time, a click on the chart marks the closest sample and shows its
value in a label; another click moves it, and a click on the point or Esc
clears it. With the chart focused, the ← and → arrows go to the previous or
next sample. The label and the keyboard use are explained in "Marking a
point", in the Real Time section.

In History, also:

- the point is cleared when you change the variables or the mode, or if it
  falls outside the analysis window;
- if the chart shows averages (long windows) and you move the window, the
  point moves to the closest sample instead of being lost;
- during playback, a point marked ahead of the cursor is not shown until the
  cursor reaches it.

## Exporting

Above the chart there are two buttons:

- **`Export PNG`**: downloads an image of the chart **exactly as it looks**:
  from the start of the window up to the cursor. The image includes the
  operation, the variables, the window and the cursor position. If a marked
  point is shown, the image includes it with its label.
- **`Export table`**: downloads a **CSV** file with **all the samples of the
  whole window** (not only up to the cursor, and not averaged), with the
  chosen variables. If none is chosen, it includes all 34 reactor variables.

The file names state the operation, the variables and the window, in time
from the start of the operation. For example:

`SSE_OP-2025-001_LOGA1-POTM4_00h05m00s-01h30m00s.csv`

The CSV is prepared to open with a double click in a spreadsheet set to
Spanish (Excel or LibreOffice Calc), which is what the RA-0 students use.
The format is the same whatever the language of the SSE:

- columns are separated by semicolons (`;`) and decimals use a comma. In a
  spreadsheet set to English, import it indicating those two characters;
- the first row has the column names: `timestamp` and one column per
  variable with its unit, for example `POTM4 [W]`;
- there is one row per sample (one per second);
- the `timestamp` is in ISO 8601 format and in **UTC**, not in Argentine
  time (UTC−3): `2025-03-14T13:05:00.000+00:00` is 10:05 in Córdoba;
- if a variable has no data in a sample, the cell is empty (it is not a
  zero).
