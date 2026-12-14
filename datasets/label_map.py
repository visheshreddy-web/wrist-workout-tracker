"""One master exercise list. Every source label maps to a canonical name.

None  -> drop the segment (device taps, invalid, notes...).
'rest'  -> standing / sitting still between sets (for set detection).
'other' -> non-exercise movement (stretching, adjusting the band...). Useful negatives.
"""

RECOFIT = {
    "Bicep Curl": "bicep_curl", "Biceps Curl (band)": "bicep_curl",
    "Two-arm Dumbbell Curl (both arms, not alternating)": "bicep_curl",
    "Alternating Dumbbell Curl": "bicep_curl",
    "Band Pull-Down Row": "lat_pulldown",
    "Box Jump (on bench)": "box_jump", "Burpee": "burpee",
    "Butterfly Sit-up": "sit_up", "Sit-up (hands positioned behind head)": "sit_up", "Sit-ups": "sit_up",
    "Crunch": "crunch", "V-up": "v_up", "Russian Twist": "russian_twist",
    "Pushups": "push_up", "Pushup (knee or foot variation)": "push_up",
    "Chest Press (rack)": "bench_press", "Dip": "dip",
    "Dumbbell Deadlift Row": "deadlift_row",
    "Dumbbell Row (knee on bench) (label spans both arms)": "dumbbell_row",
    "Dumbbell Row (knee on bench) (left arm)": "dumbbell_row",
    "Dumbbell Row (knee on bench) (right arm)": "dumbbell_row",
    "Lawnmower (label spans both arms)": "dumbbell_row", "Lawnmower (left arm)": "dumbbell_row",
    "Lawnmower (right arm)": "dumbbell_row",
    "Dumbbell Squat (hands at side)": "squat", "Squat": "squat",
    "Squat (arms in front of body, parallel to ground)": "squat", "Squat (hands behind head)": "squat",
    "Squat (kettlebell / goblet)": "squat", "Squat Jump": "jump_squat", "Wall Squat": "wall_sit",
    "Lunge (alternating both legs, weight optional)": "lunge", "Walking lunge": "lunge",
    "Elliptical machine": "elliptical", "Rowing machine": "rowing_machine",
    "Running (treadmill)": "running", "Walk": "walk", "Jump Rope": "jump_rope",
    "Jumping Jacks": "jumping_jack", "Fast Alternating Punches": "punches",
    "Kettlebell Swing": "kettlebell_swing", "Medicine Ball Slam": "ball_slam", "Wall Ball": "wall_ball",
    "Lateral Raise": "lateral_raise", "Seated Back Fly": "rear_delt_fly",
    "Shoulder Press (dumbbell)": "shoulder_press", "Squat Rack Shoulder Press": "shoulder_press",
    "Overhead Triceps Extension": "overhead_tricep_extension",
    "Overhead Triceps Extension (label spans both arms)": "overhead_tricep_extension",
    "Triceps Kickback (knee on bench) (label spans both arms)": "tricep_kickback",
    "Triceps Kickback (knee on bench) (left arm)": "tricep_kickback",
    "Triceps Kickback (knee on bench) (right arm)": "tricep_kickback",
    "Triceps extension (lying down)": "skull_crusher", "Triceps extension (lying down) (left arm)": "skull_crusher",
    "Triceps extension (lying down) (right arm)": "skull_crusher",
    "Plank": "plank", "Side Plank Left side": "plank", "Side Plank Right side": "plank",
    "Power Boat pose": "plank",
    "Rest": "rest", "Non-Exercise": "other", "non-exercise": "other",
    "Static Stretch (at your own pace)": "other", "Static stretch": "other",
    "Dynamic Stretch (at your own pace)": "other", "Repetitive Stretching": "other",
    "Arm Band Adjustment": "other", "Arm straight up": "other",
    # dropped
    "<Initial Activity>": None, "Device on Table": None, "Invalid": None, "Note": None,
    "Unlisted Exercise": None, "Tap IMU Device": None, "Tap Left Device": None, "Tap Right Device": None,
}

MMFIT = {
    "squats": "squat", "pushups": "push_up", "dumbbell_shoulder_press": "shoulder_press",
    "lunges": "lunge", "dumbbell_rows": "dumbbell_row", "situps": "sit_up",
    "tricep_extensions": "overhead_tricep_extension", "bicep_curls": "bicep_curl",
    "lateral_shoulder_raises": "lateral_raise", "jumping_jacks": "jumping_jack",
    "non_activity": "other",
}

CROSSFIT = {
    "Push ups": "push_up", "Pull ups": "pull_up", "Burpees": "burpee", "Dead lifts": "deadlift",
    "Box jumps": "box_jump", "Squats": "squat", "Crunches": "sit_up", "Wall balls": "wall_ball",
    "KB Press": "shoulder_press", "KB Squat press": "thruster", "Kettle B swings": "kettlebell_swing",
    "Null": "other",
}

METAMOTION = {"bench": "bench_press", "dead": "deadlift", "ohp": "shoulder_press",
              "row": "barbell_row", "squat": "squat", "rest": "rest"}


def canonical(source_map, label):
    """Return canonical name, None to drop. Unknown labels raise so nothing is silently mislabelled."""
    if label not in source_map:
        raise KeyError(f"unmapped label: {label!r}")
    return source_map[label]
