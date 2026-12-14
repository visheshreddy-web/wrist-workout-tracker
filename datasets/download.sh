#!/bin/bash
R="$1"; L="$2"
dl(){ name=$1; out=$2; url=$3; echo "START $name"; if curl -fL --retry 3 -C - -o "$R/$out" "$url" 2>"$L/$name.err"; then echo "DONE $name $(du -h "$R/$out" | cut -f1)"; else echo "FAILED $name (see logs/$name.err)"; fi; }
dl recgym recgym/recgym.zip "https://archive.ics.uci.edu/static/public/1128/recgym:+gym+workouts+recognition+dataset+with+imu+and+capacitive+sensor-7.zip" &
dl rpe_curls rpe_curls/rpe.zip "https://zenodo.org/records/17259404/files/j-tom03/IMU-EMG-RPE-Estimation-v1.1.zip?download=1" &
dl metamotion metamotion/repo.zip "https://github.com/imahrous13/Tracking-barbell-exercises-with-ml/archive/refs/heads/main.zip" &
dl mmfit mmfit/mm-fit.zip "https://s3.eu-west-2.amazonaws.com/vradu.uk/mm-fit.zip" &
dl recofit_single recofit/singleonly.mat "https://github.com/microsoft/Exercise-Recognition-from-Wearable-Sensors/raw/refs/heads/main/exercise_data.50.0000_singleonly.mat" &
dl recofit_multi recofit/multionly.mat "https://github.com/microsoft/Exercise-Recognition-from-Wearable-Sensors/raw/refs/heads/main/exercise_data.50.0000_multionly.mat" &
wait; echo "ALL FINISHED"
