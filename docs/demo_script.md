# Team 27 final demo: 5-minute screen recording

Record at 1440 x 900 or larger with the browser zoomed to 100%. Before you start:

```sh
./setup_db.sh            # fresh database, so the counts match the script
export LLM_API_KEY=...   # so the assistant segment works
./run_app.sh
```

Open http://127.0.0.1:5000 and close every other tab. Times are cumulative. Read the narration as written or in your own words; the actions are what the viewer must see.

## 0:00 to 0:30 Overview

**Show:** the Overview page for run 12-18-6-1541.

**Say:** "This is Fab Execution Intelligence, our web app on the Phase 2 PostgreSQL database: 18 runs of a two-stage semiconductor factory simulation, 12 machines, 11,826 state intervals and 2,544 wafer buffer snapshots. The overview answers one question for a run: how did each machine spend its time? Here a2 was busiest at 7.55 percent and d1 and d2 sat idle 99.2 percent of the run. The timeline shows every machine's states; dark teal is processing."

**Do:** hover one block on the timeline, then change the Run menu to 27-0-9-1496 and back.

## 0:30 to 1:20 Runs: timeline, create, edit, delete with CASCADE

**Do:** click Open full timeline. Click First 5,000. Click a block to open its event, then go back.

**Say:** "Each run has its own timeline and per-machine utilization table."

**Do:** Simulation runs, New run: ID `DEMO_RUN`, horizon `-5`, Create run.

**Say:** "A negative horizon is rejected by our CHECK constraint, and the app says which rule." 

**Do:** change the horizon to `1000`, Create run. Click Edit, change it to `1200`, Save. Click Delete.

**Say:** "Before deleting, the app shows how many events and buffer records the cascade will remove." Click Delete run.

## 1:20 to 2:10 Machines, events and buffers

**Do:** Machines, Delete on a1, accept the browser prompt.

**Say:** "a1 has state history, so ON DELETE RESTRICT refuses the delete."

**Do:** State events. Filter Run 12-18-6-1541, Machine c1, Phase Any busy step. Open an event.

**Say:** "Dashes are NULLs: step and processing time apply only to busy phases, transport time only to transporting. The panel on the right is this state's buffer snapshot."

**Do:** open event 126 using the top search box (type `126`, Enter). Point to the three waiting wafers. Click New event from the events page: run 12-18-6-1541, machine c1, phase busy_2, start 60000, end 60010, no processing time, Create event.

**Say:** "A busy phase without a processing time breaks the step rule, so the database rejects it and the form keeps what we typed." Fill processing time `10`, Create event. On the new event, Add a buffer snapshot with input `Pb1 Pb2`, then delete the event and say "its snapshot goes with it."

**Do:** Buffer records, Follow a wafer `Pb12`.

## 2:10 to 3:20 The five operational requests

**Do:** Operational requests. Click through the tabs, pausing on each result.

**Say:**
1. "Idle time: machines ranked by idle time in a run; d1 and d2 lead with 49,609.38 units."
2. "Utilization: pick any machines. c1 and c2 are each 1.12 percent. Let me add a2." (Ctrl-click a2, Run query.)
3. "Long transfers: 1,606 transport events above 2.1 units, with the phase just before each, from a LAG window function." Change the threshold to 2.5 and run.
4. "Slowest steps: steps 5, 1 and 3 have the highest average processing time."
5. "Buffer backlog: 424 loading moments with three or more wafers waiting, a join across all four tables."

**Do:** open "The SQL behind this answer" once, and click Download CSV once.

## 3:20 to 3:45 Analysis window (INSERT, UPDATE, DELETE)

**Do:** open run 12-18-6-1541, scroll to Analysis window, machine c1, 5000, Create window run.

**Say:** "This copies c1's 90 states and 35 buffer records into a new run and updates its horizon to the last copied end, so c1 shows 15.20 percent over its active stretch." Delete the window run.

## 3:45 to 4:35 KPI and SQL tools, and the assistant

**Do:** KPI and SQL tools. Machine KPI is already showing c1. Read-only SQL: run the sample query, then replace it with `DELETE FROM machines` and run.

**Say:** "These tools use a read-only connection with an 8 second timeout, so even a disguised write is refused by PostgreSQL."

**Do:** Ask the assistant. Click the example "Compare utilization of c1 and c2 in run 12-18-6-1541." and Ask. Open the lookups under the answer.

**Say:** "The model can only reach the data through those three tools, and every lookup it made is shown, so its numbers can be checked against the KPI tool: 1.12 percent."

## 4:35 to 5:00 Schema and wrap-up

**Do:** Schema page; open one Keys and CHECK constraints section.

**Say:** "All four entities, all attributes and the three relationships from our design are in the app, read live from PostgreSQL. The code, database dump and user manual are in our GitHub repository. Thank you."
