cd /tmp/claude-0/-home-user-Morsalinmorsa/256700c8-01bb-53a3-ac0b-4bdd57d2caa1/scratchpad/fox
run() { for k in $@; do s=$(date +%s); RESUME=1 blender -b --factory-startup -P scripts/fox.py -- $k /tmp/claude-0/-home-user-Morsalinmorsa/256700c8-01bb-53a3-ac0b-4bdd57d2caa1/scratchpad/fox/renders/s$k 540 2>&1 | grep -E "SHOT_DONE|Traceback"; echo "shot $k took $(($(date +%s)-s))s" >> /tmp/claude-0/-home-user-Morsalinmorsa/256700c8-01bb-53a3-ac0b-4bdd57d2caa1/scratchpad/fox/render.log; done; }
run 1 3 5 7 9 &
run 10 8 6 4 2 &
wait
echo ALL_DONE
