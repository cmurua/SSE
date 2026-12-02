<!-- English version of es/introduccion.md (task 7.5). Spanish is the
     reference: change it first and then bring the change here. -->

# Introduction

The Teaching Support System (SSE) shows the operating variables of the RA-0
nuclear research reactor of the Universidad Nacional de Córdoba. It is meant
for students and teachers to follow the reactor's practical sessions and
experiments live, and to review past operations afterwards.

The top menu gives access to the sections of the system:

- **Real Time**: the reactor variables live, while an operation is in
  progress.
- **History**: finished operations, to go through them and export their
  data.
- **Help**: this guide.
- **About RA-0**: general information about the reactor.

The `SSE` logo takes you to the Home screen, and the **?** icon to this Help.

## A read-only system

The SSE is a **read-only** system: it shows what the reactor instruments
measure, but it does not allow controlling the reactor or changing any data.
Nothing done in the system has any effect on the plant.

## Signing in

You sign in with your **UNC account**, the same one used by the other
systems of the University. There is no need to create a separate user.

1. On the sign-in screen, press `Sign in with UNC account`.
2. The browser goes to the UNC Authenticator. Enter your username and
   password there.
3. Once validated, you return to the SSE, on the screen you wanted to open.

If you have already signed in to another UNC system in the same browser, the
Authenticator may not ask for your password again.

The SSE never receives or stores your password: you always sign in at the
UNC Authenticator. That is why, if you forgot it or need to change it, you
have to do it through the UNC channels, not in the SSE.

If signing in does not complete, the sign-in screen shows the reason:

- **Sign-in could not be completed**: try again.
- **The UNC Authenticator is not available**: the problem is on the
  Authenticator's side. Wait a few minutes and try again.
- **The session was closed**: the session expired. Sign in again.

To leave, use `Log out` in the top menu. This also closes your session at
the UNC Authenticator, so the next sign-in asks for your username and
password again. On a shared computer, always log out when you finish.

## Logout due to inactivity

After **5 minutes without activity**, the system closes the session on its
own. Using the system counts as activity: moving the mouse, clicking,
typing, scrolling, or touching the screen on a phone or tablet.

**Watching Real Time live also counts as activity**, even if you do not
touch anything: while you are on Real Time, with the tab visible and data
arriving from an operation in progress, the session does not close. This
way a whole practical session can be followed without moving the mouse.

These do not count as activity:

- An SSE tab that is not visible (behind another tab or with the window
  minimised), even if it is the Real Time one.
- Leaving any other screen open without using it, for example Home or Help.
- Playing back a past operation: it is not live.

**Advance warning.** After 4 minutes without activity a warning appears
with a 60-second countdown and two options:

- `Stay signed in`: the session stays open and the countdown starts over.
- `Log out now`: closes the session immediately.

If nobody answers, the session closes when the countdown ends, also at the
UNC Authenticator, and you go back to the sign-in screen with the message
"Your session was closed due to inactivity".

If you have the SSE open in several tabs, activity in any of them keeps the
session open in all of them, and the warning appears and closes in all of
them at the same time.

The server also checks inactivity on its side. If the computer goes to
sleep or the browser is closed, after more than 5 minutes you have to sign
in again.

## Reactor state

The indicator in the top bar always shows, on every screen, whether the
reactor is operating:

![Top bar with the reactor state indicator while the reactor is operating](../img/introduccion-estado-reactor-en.png)

- **OPERATING** (pulsing green dot): an operation is in progress. Real Time
  shows the data live.
- **STOPPED** (pulsing grey dot): the reactor is not operating. Real Time is
  not available; earlier operations can be reviewed in History.
- **NO CONNECTION** (steady amber dot): the system does not know the state
  of the reactor. Either the connection to the server was lost or the server
  stopped receiving the reactor signal; hovering over the indicator tells
  you which. **It does not mean the reactor is stopped.** The system retries
  on its own and the indicator updates as soon as the signal returns.
- **CONNECTING** (steady grey dot): the system is checking the state of the
  reactor. It shows for a moment when the SSE opens.

The indicator updates on its own, without reloading the page. The dot
pulses while the signal is up to date; if it stays still, there is no data
from the reactor. The state comes from SERMO, the signal with which the
reactor reports that it is in OPERATION mode (see the Glossary).

## Language

The SSE is available in Spanish, English and Portuguese. To change the
language, use the flag button to the right of the reactor indicator: the
change applies immediately, without reloading the page, and is remembered
for next time.
