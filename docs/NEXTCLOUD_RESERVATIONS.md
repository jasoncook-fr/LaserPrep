# Nextcloud Reservations — Development Guide

> Status: integration groundwork is implemented; operational student booking is not yet integrated into the LaserPrep workflow.
>
> Working branch: `feature/nextcloud-reservations`

This document is the restart point for development of the Nextcloud reservation workflow. It records the current implementation and verified institutional behaviour, then identifies the work that should resume once the booking-time estimator is ready.

## 1. Purpose and intended responsibility split

LaserPrep should estimate the machine time required for a project and direct the student to the appropriate Nextcloud booking page. The student chooses the actual date and time. Nextcloud remains responsible for presenting availability, accepting the booking, and preventing conflicting reservations.

The intended division is:

- **LaserPrep:** process and assess the project, obtain a runtime estimate, determine an appropriate reservation duration, select the correct machine-specific appointment configuration, and send the student its booking link when the project is eligible.
- **Nextcloud Calendar:** provide the student-facing booking page, show available slots, create the confirmed calendar event, and enforce conflicts between appointment configurations sharing the same calendar.
- **CalDAV integration:** allow LaserPrep to read calendar events and, later, associate confirmed reservations with submitted projects.

LaserPrep is not intended to become a student-facing booking portal. Do not add a LaserPrep web interface or expose LaserPrep endpoints to students for this workflow.

## 2. Current implementation

The reservation work is isolated on `feature/nextcloud-reservations`. The current code is deliberately read-only with respect to Nextcloud.

| File | Responsibility |
|---|---|
| `nextcloud_reservations.py` | Standard-library Nextcloud client, CalDAV calendar discovery and event reading, iCalendar parsing, appointment-configuration lookup, and advisory availability calculation. |
| `reservation_duration.py` | Convert a machine runtime into a required session length and select a suitable duration/configuration without underbooking. |
| `config.py` | Reservation overhead and explicit mapping from LaserPrep machine identifiers to Nextcloud calendar URIs. |
| `tools/inspect_nextcloud_reservations.py` | Inspect calendar events without changing them. |
| `tools/inspect_nextcloud_appointment_configs.py` | Inspect appointment configurations without changing them. |
| `tools/preview_nextcloud_reservation.py` | Preview the selected machine-specific configuration and booking URL for a hypothetical runtime. It does not create a booking. |
| `tests/test_nextcloud_reservations.py` | Tests for iCalendar parsing, CalDAV event handling, availability calculations, and appointment-configuration discovery. |
| `tests/test_reservation_duration.py` | Tests for session-duration calculations and selection of duration tiers/configurations. |
| `tests/test_reservation_preview.py` | Tests for the read-only preview diagnostic. |

The implementation uses Python's standard library and reuses the existing Nextcloud credentials file. It does not require the Python `requests` package.

### Credentials and TLS

The client reads the existing configuration at:

```text
~/.config/laserprep/email.env
```

It reuses `NEXTCLOUD_URL`, `NEXTCLOUD_USERNAME`, and `NEXTCLOUD_APP_PASSWORD`, plus the existing optional certificate file:

```text
~/.config/laserprep/certs/HARICA-GEANT-TLS-E1.pem
```

Do not put credentials, app passwords, appointment tokens, or private booking URLs in source control, test fixtures, ordinary logs, or this guide. Do not ask the user to paste credentials into chat.

## 3. Verified Nextcloud behaviour

The following points were tested against the institution's Nextcloud installation, rather than inferred only from documentation.

- The server is Nextcloud 35.0.4.3, with Calendar app 6.7.1.
- The existing `ateliermaquette` account can authenticate using the app password already configured for LaserPrep.
- CalDAV calendar discovery works using `PROPFIND`.
- CalDAV event reading works using `REPORT` and a `calendar-query`.
- A temporary test event was successfully created and deleted through CalDAV (`PUT` / `DELETE`), confirming write access. The production integration should not use this capability unless a future requirement explicitly calls for it.
- Actual Nextcloud appointment bookings were observed as VEVENTs in their configured target calendar. Events include a UID, DTSTART/DTEND, status, attendee information, and an `X-NC-APPOINTMENT` property.
- Appointment configurations have fixed durations. The duration cannot be chosen individually by LaserPrep at the time of booking.
- Multiple appointment configurations that target the same calendar share availability. A 60-minute booking made through one configuration prevented overlapping 30-minute slots through another configuration, and vice versa.
- Manually created calendar events also need to block availability; availability must not be calculated from appointment events alone.
- The public booking page URL pattern for the installed Calendar version is `/apps/calendar/appointment/{token}`.

### Current appointment configuration layout

The Nextcloud account currently has eight intended configurations: four duration tiers for each laser.

| Machine | Duration tiers | Target calendar URI |
|---|---|---|
| 100W | 30, 60, 90, 120 minutes | `laserprep-test` |
| 60W | 30, 60, 90, 120 minutes | `60w-laser` |

All eight configurations use a 30-minute increment and are set to PRIVATE. The visible name of the 100W calendar is currently `100W-LASER`; its underlying CalDAV URI remains `laserprep-test`. The 60W calendar's visible name should be checked in Nextcloud if it becomes relevant.

The names and tokens of individual appointment configurations are retrieved live from Nextcloud. Do not hardcode tokens or recreate configurations in code. Do not delete, rename, or modify the eight intended configurations as part of routine development.

The mapping in `config.py` currently identifies machines by stable calendar URI:

```python
RESERVATION_MACHINE_CALENDARS = {
    "100W": "laserprep-test",
    "60W": "60w-laser",
}
```

The human-readable 100W calendar name is recorded separately in `RESERVATION_MACHINE_CALENDAR_NAMES`. Keep machine identity and calendar URI distinct from the visible display name.

### Nextcloud endpoint caveat

Reading appointment configurations uses the Calendar app endpoint:

```text
GET /apps/calendar/v1/appointment_configs
```

This is a Calendar-app-specific endpoint, not a general CalDAV operation. Its behaviour may depend on the installed Calendar app version. The current implementation only reads it.

Attempts to create appointment configurations using POST did not behave as expected: the endpoint returned the configuration list rather than creating a configuration. A separate harmless POST route test returned HTTP 405. Do not continue experimenting with configuration-creation requests without coordination with the institutional IT team. Appointment configurations are currently managed manually in the Nextcloud interface.

## 4. Runtime-to-reservation calculation

The current calculation is intentionally independent of the experimental estimator.

1. Accept a machine runtime in seconds.
2. Round the runtime up to the next whole minute.
3. Add the configured session overhead.
4. Select the shortest appointment configuration on the selected machine's calendar whose fixed duration is at least the required session length.
5. If no suitable configuration exists, fail clearly. Never silently choose a shorter duration or a different machine's calendar.

The current setting in `config.py` is:

```python
RESERVATION_SESSION_OVERHEAD_MINUTES = 23
```

This is a provisional combined allowance for setup, material positioning, removal, clearing the machine, and a safety buffer. It is configurable; it should be reviewed against real workshop practice before operational use.

The estimator must eventually provide a machine runtime in seconds. Its output must represent the runtime quantity agreed for scheduling; do not assume that a geometry-only estimate or laser-on time is equivalent to a complete machine cycle.

## 5. Read-only diagnostics

Run these from the repository root with the project's Python environment active.

Inspect calendars and events:

```bash
python tools/inspect_nextcloud_reservations.py
```

Inspect the live appointment configurations:

```bash
python tools/inspect_nextcloud_appointment_configs.py
```

Preview the duration tier and booking link for a hypothetical runtime:

```bash
python tools/preview_nextcloud_reservation.py 100W 2220
python tools/preview_nextcloud_reservation.py 60W 2220
```

The last argument is machine runtime in seconds. These preview commands read configuration and Nextcloud data but do not create bookings or calendar events. Treat the printed booking URL as private because it contains the appointment token.

Run the unit tests:

```bash
python -m unittest discover -s tests
```

The reservation work previously passed the test suite during development. Re-run the suite after pulling the latest branch and before making further changes; do not treat an earlier test result as proof that a later revision has been tested.

## 6. What is deliberately not decided yet

Do not implement the workflow trigger or student-facing email integration until the time estimator work has progressed enough to answer the following questions.

- **Machine selection:** where and when is the 60W/100W choice made, and where is it stored?
- **Estimator contract:** which estimator output is suitable for scheduling, in what units, and with what confidence or limitations?
- **Project acceptance:** what exact processing result makes a project eligible for a booking invitation?
- **Multi-PDF projects:** how should the project-level decision aggregate the results of all PDFs, including unchanged/cached PDFs?
- **Booking invitation timing:** at which point in the accepted-project workflow should the invitation be sent?
- **Revisions and duplicate invitations:** what should happen when a student changes files after receiving a booking link, or submits another version?
- **Association:** how should a confirmed Nextcloud event be associated with the relevant student project/job?
- **Operational policy:** are the current 23-minute overhead and 30/60/90/120-minute tiers appropriate for actual workshop use?

The earlier discussion considered a strict acceptance rule in which every PDF would need to pass without warnings or alerts. This was a proposed rule, not an agreed or implemented policy. Revisit it after inspecting the estimator and the actual project-processing/reporting states. Do not encode it as a requirement yet.

Likewise, the current `60W` and `100W` identifiers are used by the reservation preview tool, but the correct point in the existing LaserPrep workflow to select a machine has not yet been established.

## 7. Recommended next steps after the estimator is ready

Work through these in order. Keep the reservation branch independent of the estimator branch until the estimator interface and behaviour are stable.

1. **Review the estimator output.** Establish exactly what runtime it predicts, units, validation status, supported job types, and known failure/uncertainty cases.
2. **Agree on the estimator-to-reservation interface.** Prefer a small explicit input contract (machine identifier plus predicted runtime in seconds, with any necessary validity/status information). Do not import experimental estimator internals into the reservation module.
3. **Map machine selection.** Inspect the current operator/project workflow and decide where the machine identifier originates and how it is persisted.
4. **Define project eligibility.** Trace the real processing states and reports, including cached PDFs and projects containing multiple PDFs. Agree the rule before coding a trigger.
5. **Define invitation lifecycle.** Decide when invitations are sent, how duplicates and revised projects are handled, and what the student should be told.
6. **Implement a dry-run integration first.** Given a project, machine and accepted runtime, show the selected appointment configuration and intended email content without sending anything or creating a booking.
7. **Add isolated tests.** Cover machine/calendar separation, duration boundaries, no suitable tier, rejected/uncertain estimates, multi-PDF acceptance, cached results, revised projects, and duplicate invitation prevention.
8. **Implement the student invitation.** Reuse the existing notification/email infrastructure, but keep booking invitations distinct from the current processing-completion notification.
9. **Read back confirmed bookings.** Use CalDAV to retrieve events and design a reliable project/job association. Do not create bookings on behalf of students.
10. **Coordinate any live test with IT.** Agree the test window and cleanup plan in advance. Use test configurations/calendars where possible and verify that test bookings/events are removed afterward.

## 8. Safety and compatibility rules

- Keep the integration local/backend. Students use Nextcloud's booking page.
- Keep the reservation client read-only by default. No automatic booking, event creation, appointment-config creation, update, or deletion.
- Never delete or modify the eight intended appointment configurations.
- Never select a configuration from the other machine's calendar, even if it has a suitable duration.
- Never underbook. If no tier is long enough, report that condition for operator attention.
- Do not expose app passwords or appointment tokens in logs, reports, source control, or this guide.
- Preserve normal TLS certificate verification.
- Use Python's standard library unless a dependency is justified and explicitly reviewed.
- Treat Calendar-app-specific endpoints as version-sensitive; document and verify behaviour against the installed app version.
- Do not change the estimator branch or its in-progress work as part of reservation development.

## 9. Development branch and working-tree precautions

Reservation work belongs on `feature/nextcloud-reservations`. The estimator work is on a separate branch, `feature/booking-estimator-v1`.

The original local LaserPrep checkout has contained unrelated, uncommitted estimator work. Keep using the separate reservation worktree:

```text
~/dev/LaserPrep-reservations
```

Do not stash, reset, clean, switch branches in, or otherwise disturb the original estimator checkout. Pull reservation changes into the reservation worktree only.

When resuming, start by checking the branch and working-tree status, then pull the latest reservation branch:

```bash
cd ~/dev/LaserPrep-reservations
git status --short --branch
git pull
```

If the worktree is not clean, inspect the changes before pulling or editing. Do not overwrite local work.

---

## Current stopping point

The Nextcloud connection, event reading, configuration discovery, duration-tier selection, machine-calendar isolation, and read-only preview are implemented. The institutional behaviours needed for this design have been tested. The remaining work is to connect this foundation to a validated runtime estimator and then make the workflow decisions listed above.

**Resume here:** finish and validate the booking-time estimator first. Then return to section 7 and work through the decisions in order.
