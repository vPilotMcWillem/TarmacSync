# -*- coding: utf-8 -*-
# Central TarmacPilot configuration/constants.
NAME = "TarmacPilot"
VERSION = "beta v1.0.22"            # must equal "version|" in skunkcrafts_updater.cfg

SIG = "tarmacpilot.atd"

DESC = "TarmacPilot is an ATD, Autonomous Taxi Drive, for X-Plane 12: it plans the taxi route, steers along it and keeps your taxi speed; you stay the captain"

LIMIT_KT = 30.0           # pilot 08-12: 30 kt is the guideline maximum on a straight; below it the situation decides

HOLD_STOPPED_M = 16.0     # holding point: steering switches off when the aircraft stands this close to the runway pavement

HOLD_FORCE_M = 1.5        # ... or, if it did not stop (the aircraft does not allow braking), at this distance

MAX_ACTIVE_KT = 60.0      # boven deze snelheid doet het script niets (landing/opstijgen)

CURVE_SLOWDOWN = True     # adaptive: slow down for bends and exits that are coming up (and for the end of a taxiway, holding points)

TURN_KT = 10.0            # snelheid in een scherpe bocht

MIN_STEER_KT = 0.2        # pre-position nosewheel almost from standstill; geometry controller still rate-limits it

# V3.4.4 automatic taxi-thrust. The route controller may add only a small ground thrust
# demand while a valid planned route is active. Pilot throttle/brake input always wins.
AUTO_TAXI_THRUST = True
AUTO_THR_TARGET_KT = 25.0
AUTO_THR_MIN = 0.08
AUTO_THR_START = 0.30
AUTO_THR_MAX = 0.60
AUTO_THR_KP = 0.045
AUTO_THR_HOLD_BASE = 0.06      # feed-forward thrust after pilot releases at the chosen speed
AUTO_THR_HOLD_PER_KT = 0.004   # extra feed-forward for higher held taxi speeds
AUTO_THR_PILOT_OVERRIDE = 0.12
MANUAL_SPEED_TAKEOVER_THR = 0.16  # pilot lever above this value owns speed completely
MANUAL_SPEED_RELEASE_THR = 0.08   # near idle: pilot releases speed takeover; adaptive cruise resumes
SPEED_SET_MIN_KT = 0.5          # below this, releasing throttle means a 0 kt setpoint
AUTO_THR_STOP_MARGIN_M = 25.0
ROUTE_REPLAN_OFF_M = 12.0
ROUTE_LEADIN_ZONE_M = 45.0      # the first metres of a route (its lead-in): a large heading error is allowed there
ROUTE_START_OFF_M = 40.0        # first acquisition of a new route: the nose wheel may stand this far from the line (the lead-in brings it onto it)
ROUTE_REPLAN_DELAY_S = 2.0

ACQUIRE_M = 15.0          # taxilijn oppakken binnen zoveel meter

ACQUIRE_ANGLE = 50.0      # en met maximaal zoveel graden verschil in richting

LEFT_PENALTY = 0.0          # retained for compatibility; routing uses explicit right-entry policy below
LEFT_FORK_PENALTY = 300.0        # EVERY fork with two ways: the right one is taken; a left turn costs this many metres more (pilot rule)
RIGHT_ENTRY_LEFT_PENALTY = 220.0  # off-network split: prefer the right/direct lane unless it is invalid/unconnected
FAR_START_SPAN_M = 100.0          # far from every taxi line: the taxi lines up to this much further than the nearest are candidates
FAR_OFF_PAVEMENT_COST = 3.0       # ... every unpaved metre of the way there counts this much extra
STAND_EDGE_CANDIDATES = 20        # turns onto a stand at the pavement edge: the best this many are judged
STAND_UNPAVED_MIN_M = 9.0         # ... the least unpaved one is used when it is at most this many metres
STAND_UNPAVED_FRAC = 0.25         # ... or this share of the turn
RIGHT_ENTRY_MIN_SIDE_M = 2.0      # candidate entry must be clearly right/left of the aircraft nose

# Route choice by PRIORITY, as in road traffic (07-12 the pilot): 1 never an extra runway crossing, 2 the right direction (live
# traffic, keep right, counterclockwise to the runway / clockwise to the gate with more than one runway), 3 fewest bends, 4 distance.
DISTANCE_WEIGHT = 0.31       # 4: a metre of taxiway counts this much: one bend (TURN_EVENT_COST 62) = 200 m more taxiing
CROSSING_AS_BENDS = 4        # 1: a runway in use is not crossed to save up to this many bends
TURN_EVENT_COST = 62.0       # prefer fewer distinct turns (metres-equivalent); not blindly shortest distance

TURN_ANGLE_COST = 0.26       # prefer gentler turns when count is equal
CIRCULATION_COST = 0.6       # 2: per metre driven the wrong way round (to the runway counterclockwise, to the gate clockwise); more than one runway only
CIRCULATION_MIN_R_M = 150.0  # closer than this to the middle of the runways there is no "round"

UTURN_COST = 350.0         # route planner: what turning round costs (metres of extra route)

REACQ_M = 8.0           # further than this from the edge we think we are on: look again which taxiway we are on

LOST_M = 30.0             # verder dan dit van de lijn = lijn kwijt

HOLD_MARGIN_M = 10.0       # stoppen zoveel meter voor de baan

DECEL = 0.7               # gewenste vertraging (m/s2) richting stoppunt

MAX_BRAKE = 0.5           # maximale remkracht van het script (0..1)

BRAKE_GAIN = 0.10         # rem per knoop te hard

STEER_RATE = 2.0          # max verandering van het stuurcommando per seconde

K_CTE = 1.2               # sterkte van de zijdelingse correctie (Stanley)

K_SOFT = 1.5

USE_PURE_PURSUIT = False   # pure pursuit law (built, measured: cuts the corners, 4-5 m off the planned line in a 90 degree bend against 1.7 m for the correction + feed-forward law): OFF

PP_LOOK_MIN = 0.9         # look-ahead distance = PP_LOOK_MIN x wheelbase ...

PP_LOOK_S = 1.2           # ... + PP_LOOK_S seconds of driving

WINDUP_ON = True            # bound command to measured nose-wheel angle to prevent windup

DELTA_CAP_DEG = 55.0         # route line: never ask more nose wheel than this (08-12: 35 made the A330 main gear cut every yellow bend under ~40 m) - the real nose wheel gives about 75 degrees at command 1.0 (seen in the log: lock to lock swing)

DELTA_CAP_FOLLOW_DEG = 40.0  # cap even on unplanned taxi line to avoid lock-to-lock swings

FB_BAND_DEG = 10.0         # in a bend: the feedback may add at most this many degrees of nose wheel to the arc's own angle

YAW_DAMP = 0.0              # seconds: the steering is reduced by this x the rate of turn (deg/s)

CTE_APPROACH_MAX_DEG = 45.0   # never steer more than this towards a far line

LAT_ACC_MAX = 3.0         # m/s^2: the nose wheel angle is limited so that the side acceleration stays below this

LEAD_S = 0.8              # maximum command lead in seconds of measured nose wheel travel

GUIDE_FF_TAU = 0.30        # gentle filtering, feedforward remains early for bends

GUIDE_FB_TAU = 0.55        # do not chase a new segment / CTE sample with a full wheel reversal

GUIDE_PREVIEW_S = 1.35     # future heading preview in seconds along the continuous arc

GUIDE_RATE_FACTOR = 1.35  # commanded-wheel slew follows the real measured nose-wheel speed

USER_PEDAL_DELTA = 0.12   # pedaalbeweging die als "handmatig" telt

USER_BRAKE_DELTA = 0.15   # rembeweging die als "handmatig" telt

USER_DIFFBRAKE_DELTA = 0.20  # braking mostly on one side (differential braking) counts as steering by the pilot

REENGAGE_DELAY_S = 2.5     # after the pilot stopped steering / braking, wait this long before taking over again

RUNWAY_ALIGN_DEG = 30.0   # binnen deze hoek met de baan = op de baan

RUNWAY_EXTRA_M = 5.0      # baan telt zoveel meter voorbij de uiteinden mee (apt.dat = echt asfalt)

RUNWAY_SIDE_M = 2.0       # en zoveel meter naast de baanrand; verder = nog op de taxibaan

RUNWAY_HOLD_SIDE_M = 3.0  # stoppen voor het baanasfalt: baanrand + zoveel meter, dan nog HOLD_MARGIN_M

NET_MARGIN_M = 300.0      # the taxi net only counts inside its own area + this margin

AIR_MIN_S = 5.0           # airborne for at least this long = a flight (for the automatic switch-on after landing)

RUNWAY_CLEAR_M = 30.0     # clear of a runway = this far from the pavement edge (automatic switch-on after crossing)

SPEAK_ENABLED = True

DEFAULT_WHEELBASE = 12.0

DEFAULT_NOSE_OFFSET = 10.0

KT = 0.514444

M2KT = 1.0 / KT

LOOP_S = 0.05

DEBUG_LOG_MAX_BYTES = 5 * 1024 * 1024  # rotate at 5 MiB; keep 2 backups

DEBUG_LOG_BACKUPS = 2

USE_LIGHT_LINES = True        # use ONLY validated green taxiway centerline lights (apt.dat 120 / code 101)

LIGHT_MAX_M = 6.0          # lights further away than this are ignored (the apt.dat line is used then)

LIGHT_NEAR_M = 3.0         # with more than one light line around, only a line this close counts (or the one we follow)

LIGHT_ANGLE = 55.0         # green line must run roughly with the planned taxiway edge

GREEN_LIGHT_CODE = 101     # X-Plane apt.dat: green embedded bidirectional taxiway centerline lights

SMOOTH_PATH = True          # guide on the taxi routing network centreline, not pavement polygon outlines

FF_WEIGHT = 1.0            # how much of the bend ahead (curvature feed-forward) is steered in advance

FF_MAX_DEG = 25.0

ARC_STEER_DEG = 40.0       # a bend is driven with at most this nose wheel angle: an early, gentle arc, no sharp corner

FILLET_MIN_R = 18.0        # smallest bend radius we plan (m)

FILLET_MAX_R = 70.0

RDP_TOL = 0.25             # light points that deviate less than this from a straight line are dropped (m)

STAND_STOP_M = 0.0          # V3.4.17: aim the nose wheel AT the stand point = middle of openSAM's STOP window

STAND_DECEL = 0.45        # m/s^2: gentle braking for the last metres to the stand

MENU_HIDDEN = ()             # V3.0.4: show ALL commands, including On/Off and Follow taxi line

TAXILANE_KT = 12.0        # pilot rule: apron, taxilane, stand and hot zone max 12 kt
HOT_ZONE_KT = 12.0        # apron taxilane / gate-lane ceiling (V3.4.17: 12 was too slow in practice)

APRON_KT = 12.0            # pilot rule 08-12: apron never above 12 kt; the real speed comes from speed.apron_speed_kt
APRON_TOP_KT = 12.0        # apron/taxilane: a small aircraft on a quiet apron
APRON_BUSY_M = 250.0       # aircraft moving this close count as traffic on the apron
APRON_BUSY_STEP_KT = 1.5   # each of them takes this off the apron speed ...
APRON_BUSY_KT = 8.0        # ... down to this (busy apron, heavy aircraft)
APRON_STANDS_R = 60.0      # stands this close to the aircraft = among the stands

TAXILANE_STAND_M = 180.0   # unnamed apt.dat taxi-route edges this close to stands are treated as taxilanes

NAMED_APRON_M = 150.0       # ROUTE AUTHORITY: a named taxiway is platform only this far beside the route's own stand end
PLATFORM_ENTER_M = 80.0     # this close to a stand = on the platform, also on a NAMED route piece (EDDF N5, 26-11)
PLATFORM_LEAVE_M = 100.0    # ... until the aircraft is this far from every stand (no to and fro)
APRON_STAND_M = 120.0      # off-network measured stand/ramp area; proximity alone NEVER downgrades a named taxiway

APRON_M = APRON_STAND_M    # backwards-compatible alias; do not use as a generic "near a stand = apron" rule

STAND_SLOW_M = 60.0       # the last metres to the chosen stand: 5 kt at this distance ... 2 kt close to it

MIN_KT = 5.0              # tarmac pilot: between MIN_KT and the maximum, except when we have to stop

TRAFFIC_GAP_M = 40.0      # desired separation between X-Plane reported aircraft reference positions (not true nose-to-tail)

TRAFFIC_LOOK_M = 800.0    # worst-case low braking deceleration needs more than 500 m from 28 kt

TRAFFIC_SIDE_M = 14.0     # fallback heading corridor when no reliable route geometry exists

TRAFFIC_ROUTE_SIDE_M = 8.0 # on an active centerline, exclude aircraft on parallel taxiways

TRAFFIC_REACT_S = 1.25     # conservative allowance for sampling, brake actuation and pilot/aircraft response

CRUISE_RISE_KT_S = 14.0   # release a reduced speed limit smoothly, apply lower limits immediately

TURN_CRUISE_MAX_KT = 15.0  # requested curve limit; tighter radii may require less

TURN_CRUISE_MIN_KT = 12.0  # target in ordinary bends (NOT a minimum in unsafe tight turns)

CRUISE_REACTION_S = 2.30  # include steering / brake actuator response before a bend

CRUISE_BRAKE_MARGIN = 0.58  # conservative braking authority, actual aircraft may need more

TURN_ACC = 1.2            # m/s^2 side acceleration we accept in a bend (speed in a bend = sqrt(TURN_ACC x radius))
BEND_AT_LIMIT_KT = 5.0    # a bend that needs the nose wheel at its limit for this wheelbase is entered at this speed (07-12)
TRACK_EDGE_HALF_M = 11.5       # half the taxiway (code C/D, as pavement.TAXI_EDGE_HALF_M): the room is measured to this edge
TRACK_ROOM_SHARE = (0.23, 0.49, 0.78)  # share of the aircraft's own room to the edge used: no limit / 6 kt / 3 kt; = the old steps for an A320 (07-12)
GRIP_BY_FRICTION = ((0, 1.0), (1, 0.8), (4, 0.65), (7, 0.5), (10, 0.35))   # X-Plane runway_friction enum -> share of dry grip (ICAO RCAM good..poor)

NATO = {"A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "G": "Golf",
        "H": "Hotel", "I": "India", "J": "Juliet", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November",
        "O": "Oscar", "P": "Papa", "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango", "U": "Uniform",
        "V": "Victor", "W": "Whiskey", "X": "X-ray", "Y": "Yankee", "Z": "Zulu"}

CIJFER = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


# V3.4.16 speed / arrival corrections
THR_BRAKE_GAP_KT = 1.3     # auto-thrust targets allowed-1.3 kt; brakes only start at allowed-1 kt
THR_AXIS_MOVE_RAW = 0.06   # raw joystick change (-1..1) that counts as a real lever movement
THR_IDLE_BAND = 0.05       # lever below this (0..1) is idle: jitter there is never a takeover
STAND_REACH_M = 15.0       # arrival blue line must end within this distance of the stand
THR_REST_MAX = 0.55        # a still lever at or below this can be learned as its idle position
THR_REST_SETTLE_S = 3.0    # ... after being still this long
THR_IDLE_LEARN_KT = 3.0    # ... and only while the aircraft is (almost) stopped
SAY_REPEAT_S = 120.0       # the same callout is not repeated within this time
SAY_ONCE_PREFIXES = ("No ", "Tight turn", "Final apron", "Automatic taxi thrust blocked", "Backtrack")
GRASS_MAX_M = 6.0          # a blue route may leave apt.dat pavement for at most this (sampling/bezier tolerance)
BACKTRACK_MIN_M = 300.0    # entry further than this from the takeoff threshold = backtrack required
IDLE_RUNWAY_CROSSING_COST = 300.0      # a runway real traffic data shows not in use: crossing it weighs this much (0.3 km)
IDLE_MIN_EVENTS, IDLE_MIN_RUNWAYS = 6, 2   # ... only after this many take-offs / landings seen, on this many other runways
PUSH_MOVING_KT, PUSH_REVERSE_DEG = 0.5, 100.0     # pushback = moving, and more than this away from where the nose points
PUSH_CONFIRM_S, PUSH_DONE_STILL_S = 1.5, 5.0      # so long backwards = a pushback; standing so long after it = done
PUSH_FORWARD_KT = 4.0                             # rolling forward this fast ends the pushback at once
PUSH_FIT_M, PUSH_FIT_DEG = 12.0, 40.0         # the pushback ended this near the plan made at the gate, pointing this near its way: the plan stays
PUSH_RAY_M, PUSH_RAY_SKIP_M = 150.0, 12.0       # the pushback ends on the first taxiway straight behind the stand: within this, not nearer than this
PUSH_SECTOR_DEG = 75.0                          # no taxiway straight behind the stand: the nearest one within this angle of the tail direction
GATE_RADIUS_M, GATE_HEADING_DEG = 25.0, 30.0      # nose this close to a stand, pointing its way = still at the gate
STREAM_IS_ROUTE = True                 # the live traffic stream IS the route; the airport map only fills its gaps
STREAM_GAP_COST = 25.0                 # a metre without traffic weighs this much when the stream is searched
STREAM_MIN_SHARE = 0.5                 # at least this much of the way must be carried by the traffic to be a stream
LEVER_MIN_CMD = 0.03           # an aircraft proven to listen to its own lever only: also a little thrust goes there (bends)
# the route line (routeline.py): straight is one line, a bend is the painted arc, else one arc of our own
LINE_ARC_MIN_M, LINE_ARC_DEFAULT_M, LINE_ARC_MAX_M = 29.0, 45.0, 150.0   # the A321 needs about 29 m
LINE_RUN_TOL_M = 1.5           # the taxi network within this of one line is one straight stretch (more = a bend)
LINE_SNAP_M, LINE_SNAP_DEG = 4.0, 5.0   # paint this close and this parallel moves a straight line onto it
STRAIGHT_PAINT_TOL_M = 1.0     # paint further than this from the fitted straight line is another line
ARC_NO_PAINT_M = 6.0           # looking for the paint under a bend this far
ARC_CUT_MAX_M = 22.0           # the one arc of a bend comes at most this far inside the two taxiways (corridor 24 m)
LINE_FAR_M = 30.0              # further than this from the route's taxiways: the basic line is used
PLAN_LOOK_S = 60.0            # on the ground without a route TarmacATC looks this often for the newest SimBrief plan
CROSSING_MAX_M = 400.0         # a longer stretch of runway in the route is taxiing along it, not a crossing
CROSSING_AT_TAXI_SPEED = True  # crossing a runway at the normal taxi speed; the hot zone speed counts for the departure runway
RUNWAY_CROSSING_COST = 2000.0   # crossing a runway counts as this many metres extra: only when there is no sensible way round
BACKTRACK_COST = 1.5       # route cost per metre of runway backtrack (runway occupancy)
GRASS_RETRY_RADIUS_SCALES = (0.5, 0.25, 0.1)  # tighter corner radii tried when a route leaves pavement
MAP_PAVEMENT_TRI_BUDGET = 250   # max pavement triangles drawn per map frame (FPS guard)
RUNWAY_TAXI_KT = 20        # max speed while TarmacPilot guides a runway backtrack
RUNWAY_TAXI_STOP_BEFORE_M = 25.0  # stop this far before the threshold point (turn pad / line-up is the pilot's)
OPENSAM_STOP_SHORT_M = 0.2   # openSAM VDGS shows STOP from 0.2 m before the stand point (nose wheel)
OPENSAM_STOP_BEYOND_M = -0.5 # ... to 0.5 m beyond it
PRELOAD_CRUISE_AGL_M = 3000.0   # in cruise (this high above the ground) the destination is read at any distance, in the background
FINAL_MAX_M, FINAL_CONE, FINAL_TRACK_DEG = 46000.0, 0.04, 14.0   # lined up on a runway: within 25 NM in front of it, inside a cone, track within this
APPROACH_LOAD_AGL_M = 900.0    # airborne below this height and descending: read the airport we are really landing on
APPROACH_LOAD_SINK_FPM = 300.0 # "descending": at least this fast
APPROACH_DEST_KM = 30.0        # within this distance of the SimBrief destination that one is the airport
PRELOAD_DEST_KM = 150.0    # airborne: load the SimBrief destination airport within this distance
THR_IDLE_XP_SETTLE_S = 1.0  # lever still this long while X-Plane's throttle is idle = learn idle (also rolling)
STAND_CONNECT_MAX_M = 350.0  # longest taxiway->stand apron connector (only when fully on apt.dat pavement)
ACQ_EXTRA_MAX_M = 120.0    # painted-line acquisition may be at most this much longer than the direct way (or 2x)

FAA_ROUND_MAX_DEV_M = 20.0   # a corner rounded with the FAA radius may lie at most this far from the painted line (not used on the painted yellow line)
AXIS_STILL_EPS = 0.004        # a yaw axis that changes less than this counts as motionless
AXIS_STILL_REBASE_S = 8.0      # off-centre but motionless this long = its rest position, not pilot steering

HOLD_LINE_MARGIN_M = 6.0      # with a painted runway hold line (apt.dat line type 4): the nose wheel stops this far BEFORE that line
HOLD_LOOKAHEAD_M = 320.0      # look this far ahead along the route for a runway hold (only when the airport has painted hold lines)
# apt.dat line types of a painted taxi centre line: 1 solid yellow, 7 with broken sides, 10 / 11 their WIDE versions (large
# airports; GFLL 25-11 uses 10), +50 = with a black border
PAINTED_CENTERLINE_TYPES = (1, 7, 10, 11, 51, 57, 60, 61)
LT_SLOW_MS = 3.0                # a LiveTraffic read slower than this on X-Plane's thread is logged
HOLD_LINE_TYPES = (4, 5, 12, 54, 55, 62, 64)   # apt.dat line types of a runway hold position: 4 (spec), 54 (4 + black border), 62/64 (X-Plane 11/12 sceneries,
                                    # recognised by their geometry: short, across a taxiway, a fixed distance from the runway)
HOLD_LINE_MAX_RWY_DIST_M = 250.0    # a hold line lies within this distance of a runway edge
AXIS_CENTER_BAND = 0.04       # a yaw axis resting within this of its middle (0.5) is NEUTRAL, whatever rest value was remembered
AXIS_CENTER_STILL = 0.03      # ... when it stays within this spread
AXIS_CENTER_REBASE_S = 3.0    # ... for this long: the remembered rest value was wrong, take the middle as the rest position
PREBUILT_NEAR_M, PREBUILT_ALIGN_DEG, PREBUILT_BLEND_M = 6.0, 25.0, 25.0   # a line built beforehand fits when the nose is this near it, pointing this way; it joins the nose over this length
PREBUILT_BUDGET_S = 100.0      # the separate process builds lines beforehand for at most this long
STAND_PATH_ON = True            # follow the painted yellow line from the taxiway onto the stand (when it passes every check)
STAND_PATH_GAP_M = 25.0         # a painted line that stops may go straight on, in its own direction, this far
STAND_PATH_FINAL_M = 60.0       # the paint may end this far before the stand: the rest is straight on the stand axis
STAND_PATH_ALIGN_DEG = 15.0     # ... arriving within this of the stand heading
STAND_PATH_SEARCH_M = 300.0     # the paint may be taken up this far before the end of the taxi route
STAND_PATH_OFF_PAVEMENT_M = 3.0
GATE_LINE_MISSED = 1.0          # per metre of the painted gate line a drawn connection would skip
STAND_BRIDGE_M = 60.0         # the loose END of a painted stand line is joined to the nearest other painted line over a gap up to this size
FUNNEL_FIX_MAX_DEV_M = 35.0   # a funnel that replaces a too-sharp bend may lie at most this far from the original line
TURN_FLOOR_RADIUS_M = 30.0   # the TURN_CRUISE_MIN_KT floor only applies to bends at least this wide (tight bends: lateral acceleration decides)
TURN_TIGHT_FLOOR_KT = 10.0   # a bend of 18-30 m radius keeps at least this (the earlier rule: not below 10 kt)
SHARP_TURN_KT = 10.0          # a corner of 60 degrees or more
GEO_SOFT_BUDGET_S = 2.5      # route geometry (Python thread, shares the interpreter with X-Plane's loop): stop as soon as something usable exists
GEO_HARD_BUDGET_S = 5.0      # ... and never longer than this
GEO_AFTER_FALLBACK = 3       # arrival: after a first usable route, look at this many more candidates for one that reaches the stand
GEO_YIELD_S = 0.02           # pause between candidates so X-Plane's own loop gets the interpreter
DEVIATION_REPLAN_MIN_S = 10.0  # not more often than this: replan after leaving the route
XP_BLUE_RGB = (15, 181, 232)   # primary X-Plane blue #0FB5E8 (given by the pilot): used for ALL blue
XP_YELLOW_RGB = (255, 179, 35) # #FFB323 (given by the pilot): used for ALL yellow
XP_YELLOW = tuple(v / 255.0 for v in XP_YELLOW_RGB)
XP_BLUE = tuple(v / 255.0 for v in XP_BLUE_RGB)
# 09-12 (pilot), the fixed palette: headlines grey, text green, lines and arrows white, panels yellow with black text,
# route line blue, background dark grey (opacity from the settings slider).  No other colours.
TP_HEAD = tuple(v / 255.0 for v in (179, 188, 189))     # #B3BCBD headlines
TP_TEXT = tuple(v / 255.0 for v in (35, 193, 107))      # #23C16B text
TP_WHITE = tuple(v / 255.0 for v in (237, 250, 255))    # #EDFAFF lines, arrows
TP_BG = tuple(v / 255.0 for v in (52, 58, 64))          # #343A40 background
TP_ASPHALT = tuple(v / 255.0 for v in (108, 117, 125))  # #6C757D asphalt in the map
TP_BLACK = (0.0, 0.0, 0.0)                              # text on a yellow panel
PREPLAN_KEEP_S = 6 * 3600.0    # the prepared arrival on disk is used up to this long after it was made
NEW_FLIGHT_JUMP_M, NEW_FLIGHT_MAX_MS = 250.0, 400.0     # moved farther than this plus the fastest possible flying: a new flight
NOSE_FEEDBACK_GAIN = 0.5       # per 0.05 s: the command is corrected by this share of what the REAL nose wheel still misses
STEER_HOLD_BELOW_KT = 1.0      # (almost) standing: the command is not corrected any further (it would only wind up)
STEER_SAT_CMD, STEER_SAT_S = 0.98, 2.0   # full command this long: the aircraft cannot do what is asked, hand over
STEER_AWAY_M, STEER_AWAY_S = 4.0, 2.0    # this far from the line and getting worse this long: Tarmac Pilot off, stays off
GUARD_RELINE_S = 8.0           # beside the line: a new line from the nose wheel, at most once per this many seconds (07-12)
# Straight A......B (pilot 08-12, asked many times): the MAIN gear aims at the end point B only; the route MPC only in bends.
STRAIGHT_END_M = 25.0          # B closer than this (or than STRAIGHT_LOOK_S of driving): the bend comes, the route MPC steers
STRAIGHT_LOOK_S = 3.0
STRAIGHT_LOOK_MIN_M = 20.0     # never aim closer than this
STRAIGHT_GAIN_M = 40.0         # B further than this steers as if it were this far (else a far B gives no correction at all)
STRAIGHT_REJOIN_M = 0.5        # main gear further than this beside A-B: first back onto the line, then only B
STRAIGHT_REJOIN_WB = 2.0       # ... aiming this many wheelbases (or STRAIGHT_LOOK_S of driving) ahead on the line
YELLOW_TAKE_M = 4.0            # the painted yellow under the main gear counts up to this far beside it
YELLOW_ANGLE_DEG = 15.0        # ... and when it runs with the straight (not a crossing line)
MAIN_ON_LINE_M = 4.0        # the main gear this close to the line = on the route, wherever the nose wheel swings in a bend
STRAIGHT_TRUE_M = 0.3       # a section is driven A->B only when the whole of it lies within this of the chord
STRAIGHT_DEADBAND_DEG = 0.25   # smaller corrections are not chased (ToLiss tiller: nothing below ~0.2, then 5 deg at once)
STRAIGHT_CLEAR_M = 40.0        # no bend this close ahead: a straight, the nose wheel may be held straight (07-12)
STRAIGHT_IN_M, STRAIGHT_IN_DEG = 0.5, 1.5    # back on the line this well: hold the nose wheel straight
STRAIGHT_OUT_M, STRAIGHT_OUT_DEG = 1.2, 3.0  # this far off: correct again
GAIN_LEARN_MIN_YAW = 0.5       # the live nose wheel correction only measures while the aircraft really turns this share of what
                               # that nose wheel angle must give (a paused or frozen simulator turns nothing)
CONTINUE_MAX_KT, CONTINUE_MAX_MOVE_M = 1.0, 15.0     # CLEARANCE button: visible standing only; this far from the stop it is gone
CONTINUE_MIN_LEFT_M = 150.0    # ... and only with more route than this beyond the stop (the new route starts at the stop)
# Spoken when "All call-outs" is off (the default): only what the pilot must hear.  Everything else goes to the log only,
# so that ATC stays audible when flying online.  (text starts with -> what is said; None = as it is)
ON_OFF_CALLOUTS = ("Tarmac Pilot on", "Tarmac Pilot off", "Tarmac Pilot active")
ESSENTIAL_CALLOUTS = (
    ("Holding point. No clearance. Brake", None),
    ("Holding point.", "Holding point"),
    ("Holding point ", None),
    ("Line up runway", None),
    ("You have control. Tarmac Pilot off", None),
    ("Steering off. Brake. You have control", None),
    ("No route line. You have control", "No route line. You have control"),
    ("On the runway. Tarmac Pilot off. You have control", "You have control"),
    ("Backtrack runway", None),
    ("Backtrack complete", "Backtrack complete. Line up"),
    ("No safe route", None),
    ("No connected taxi route", None),
    ("No identified holding point", None),
    ("Release the parking brake", None),
    ("Stop first", None),
    ("Steering is not working", None),
    ("On runway", None),
    ("No brakes on this aircraft", None),
)
ROUTE_RUNWAY_STEP_M = 4.0      # the route is looked at every this many metres for the runways it goes onto
GATE_ON_EDGE_M = 4.0           # a holding position lies on a taxiway piece when it is this close to it
EARLY_CLEARANCE_M = 250.0      # ATC clears while we still taxi: CLEARANCE works from this far before the holding point
HP_CALL_M = 80.0               # 'Holding point <name>' is said when the holding position is this close ahead
HP_STOP_QUIET_S = 40.0         # ... and the stop there is then not announced a second time
STAND_HERE_M = 35.0            # 'at this stand': the aircraft or its nose is this close to the stand position
ONOFF_SETTLE_S = 1.5           # 'Tarmac Pilot on / off' waits this long: of quick flicks only the final state is said
FIRST_PIECE_M = 400.0          # first this much of the route is built and shown, then the whole route
FIRST_PIECE_TAIL_M = 100.0     # ... without its last part: up to there it is exactly the line of the whole route (measured)
BRAKE_CHECK_CMD, BRAKE_CHECK_S = 0.5, 1.0   # before the first thrust: this brake command must be taken over this long
BRAKE_WATCH_CMD = 0.35         # the brake watch looks while we command at least this much ...
BRAKE_WATCH_READ_S = 1.0       # ... the aircraft's own brake value must follow within this time ...
BRAKE_WATCH_SLOW_S = 4.0       # ... and after this long the aircraft may not be faster than when we began braking
BRAKE_WATCH_GAIN_KT = 2.0      #     (by more than this)
STEER_BUSY_SKIP_S = 3.0        # a steering method whose override stays taken this long is skipped
STALE_THRUST_MAX = 0.15        # at most this much left-over thrust is cleared (only with the pilot's own levers at idle)
REDRAW_STILL_S = 3.0           # standing this long (a pushback is over) and ...
REDRAW_LOST_M = 5.0            # the blue line is only an indication: further than this from the nose wheel, it is drawn again from there
REDRAW_ROLL_S, REDRAW_ROLL_MAX_KT = 2.0, 40.0    # rolling at any taxi speed (02-12): the line lost this long, a new line from the nose wheel while the pilot drives on
REDRAW_MOVED_M, REDRAW_OFF_M = 15.0, 8.0   # ... this far from where the line starts and this far beside it: new line from the nose
VIEW_NEAR_M = 40.0             # the shown line follows the aircraft while the nose is this close to it
TK_IDLE_RELEASE_S = 5.0        # stopped, lever still and engines at idle this long: the pilot gives no thrust, takeover over
TK_IDLE_ROLL_S, TK_IDLE_ROLL_MAX_KT = 10.0, 35.0    # the same while rolling at taxi speed, after this longer time
TK_IDLE_ENGINE = 0.10          # X-Plane's own throttle in use at or below this is idle
THR_REST_STILL = 0.02          # a lever that moved less than this during a false takeover stands at its rest position
# thrust-to-weight feed-forward: wanted acceleration (m/s^2) for the Acceleration slider at 1 and at 10, rolling resistance,
# the share of the take-off thrust idle already gives, and the most this estimate may ask for
TW_ACCEL_SLOW, TW_ACCEL_FAST = 0.20, 0.60
TW_ROLL_FRICTION, TW_IDLE_SHARE, TW_THROTTLE_MAX = 0.015, 0.07, 0.25   # idle 7 % as in the open OpenAP model (TU Delft)
# airline practice for turbofans: at most 40 % N1 to get moving / while taxiing (older Airbus A320 family notes). Only used
# when the idle N1 of the aircraft is low enough for that figure to make sense (turboprops idle much higher)
TAXI_N1_MAX, TAXI_N1_IDLE_LIMIT = 40.0, 30.0
TAXI_N1_ACCEL_MAX, TAXI_N1_ACCEL_GAP_KT = 50.0, 4.0   # up to this N1 while this far below the target speed, else TAXI_N1_MAX
HELD_N1_ABOVE_IDLE, HELD_S = 12.0, 8.0   # this much N1 above idle this long without moving: held (brake, chocks, tug): idle (08-12)
START_ACQUIRE_M = 80.0        # a new line is first looked for in its own first metres (it starts at the nose wheel) (08-12)
N1_LEAD_S = 1.5                  # engines lag: the throttle stops rising when N1 will reach the limit within this time
N1_EASE_PER_S, N1_HARD_OVER = 0.12, 6.0   # gentle way back above the limit; this far above it the quick cut stays
OFF_COURSE_LOOK_M = 40.0       # driving another way than the route: also look along the nose, braking distance plus this
HOLD_SERVES_M = 500.0      # a holding position counts when the route goes onto ITS runway (or ends at it) within this distance
LOCAL_TRAFFIC_FLOW_ON = True   # taxi traffic already in the simulator (LiveTraffic and others) as a route preference; no internet
LOCAL_TRAFFIC_POLL_S, LOCAL_TRAFFIC_HOLD_S = 5.0, 120.0   # look this often; so long after the last one the local source stays
VATSIM_TRAFFIC_ON = True       # while connected to VATSIM: its taxi traffic and ATIS (goes before LiveTraffic)
FLOW_FOLLOW_COST = 1.0         # extra planning cost per metre where nobody was seen driving this way (once enough is known)
FLOW_FOLLOW_MIN_PIECES = 3     # so many used taxiway pieces must be known before the route follows them
SOURCE_X, SOURCE_H = 138, 26      # top right of the input panel: the traffic source, click = next one
WIND_RUNWAY_ON = True          # no flight plan at all: the departure runway that lies best in the wind
WIND_RUNWAY_MIN_KT, WIND_RUNWAY_EQUAL_KT = 3.0, 1.0     # less wind says nothing; this close in headwind = equally good
OPENSKY_ON = False             # removed from settings 10-12: OpenSky gives no ground traffic; LiveTraffic is the real-world source
OPENSKY_COST, OPENSKY_MAX_DETOUR_M = 2.0, 600.0     # per metre against the seen traffic; at most this much longer
RIGHT_LANE_ON = True           # two taxiways side by side: the right one in the driving direction is the default
RIGHT_LANE_MIN_M, RIGHT_LANE_MAX_M, RIGHT_LANE_ANGLE_DEG = 40.0, 180.0, 12.0   # beside each other: this far apart, this parallel
RIGHT_LANE_COST = 1.0          # extra planning cost per metre driven on the left one
RIGHT_LANE_MAX_DETOUR_M = 300.0    # the right lane may be at most this much longer, and never adds a runway crossing
AIRAC_RUNWAY_NAMES = True      # runway names from the installed AIRAC cycle, matched to the scenery by position
LINEUP_AFTER_CLEARANCE = True  # after the early line-up clearance Tarmac Pilot taxis onto the centre line (False = stop at the holding point)
LINEUP_MIN_TURN_KT, LINEUP_FAST_RADIUS_M = 12.0, 32.0   # the line-up turn is taken at 12 kt when its radius is at least this
LINEUP_MAX_KT, LINEUP_STRAIGHT_M = 15.0, 35.0      # speed ceiling while lining up; straight piece on the centre line before the stop
LINEUP_RADII_M = (45.0, 38.0, 32.0, 28.0, 25.0)    # turn onto the centre line: the widest that stays on the pavement
INPUT_HP_FIRST = True          # input panel: click a holding point or stand, pick VIA step by step, confirm the readback
PLATFORM_STANDS_STAY_N = 2     # once on the platform it ends when fewer stands than this are still near
PLATFORM_STANDS_N, PLATFORM_STANDS_R = 0, 200.0   # 0 = OFF (30-11: made far too much platform)
MAIN_TRACK_MIN_S = 3.0          # the main gear is only followed once the nose wheel is this far past a wheelbase along the line
TRACK_MAIN_GEAR = True         # the MAIN GEAR (the wheelbase) follows the line, the nose wheel steers it; False: the nose wheel is kept on the line
OVERSTEER_ON = False           # nose wheel wide in tight bends: OFF again (30-11 evening: turned in too late)
OVERSTEER_BEND_RADIUS_M, OVERSTEER_FRACTION, OVERSTEER_MAX_M = 60.0, 0.4, 1.5   # tighter than this; share of the main gear cut; at most
SNAP_HEADING_M, SNAP_HEADING_FREE_DEG = 12.0, 45.0   # route snapping: a piece pointing the other way counts as this much farther
BEND_REACTION_S, BEND_BRAKE_MARGIN = 1.5, 0.80        # as on the good ride of 30-11 afternoon
PARTIAL_NEAR_M, PARTIAL_SHARE = 300.0, 0.5   # a route short of the stand: ends within 300 m, or covers half the way
NO_LINE_HANDOVER_S = 4.0       # no usable route line this long while rolling: Tarmac Pilot off, pilot has control
RESUME_ON_ROUTE_M = 25.0       # it switches itself on again only this close to the planned line
RUNWAY_CLEARANCE_S = 180       # a pilot clearance is for ONE runway and ends by itself after this time
PLAN_RETRY_MOVE_M = 25.0       # no route from here: do not try again (FPS!) until the aircraft moved this far or the pilot chooses again
OTHER_TAXIWAY_S = 3.0          # so long on a taxiway outside the route (rolling) before a new route is planned
LATE_BIND_WATCH_S = 120.0       # after a load: for this long, check every 2 s whether the aircraft's own datarefs have appeared (plugin load order is not guaranteed)
LATE_BIND_IDLE_S = 10.0         # ... and after that every 10 s, for as long as the plugin runs: some aircraft register theirs very late

STAND_START_M, STAND_START_KT, STAND_START_KT_PER_M = 80.0, 3.0, 0.08   # gentle pull-away from the stand (pilot, 02-12)
