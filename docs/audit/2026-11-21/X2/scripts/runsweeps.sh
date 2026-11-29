#!/bin/bash
cd "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts"
for p in history staff; do node sweep.mjs $p click > ../logs/sweep-$p.out 2>&1; done
for p in new-learner zero-credits weekly monthly pro-plus streak hindi google; do node sweep.mjs $p list > ../logs/sweep-$p.out 2>&1; done
echo done > ../logs/sweeps.done
