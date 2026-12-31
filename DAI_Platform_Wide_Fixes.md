# DAI • Two downloads for AJ’s manual comparison

## Current task for local Codex

Work in the existing app at `P:\Media Project`. For every supported platform and recording, make these two Excel downloads available together under Reports. Reuse any working export. Implement only what is missing for these downloads. Keep existing CSV support intact.

1. **Download RAW — Before QC** (`{scope_id}_{run_id}_01_RAW_Before_QC.xlsx`). Available as soon as Python has proposed tags, before AJ reviews anything. Include all original Python results, including items later edited, split, merged or rejected. Keep manual input marks separate. Preserve the original values after review. Never substitute corrected values for missing original data.
2. **Download After QC** (`{scope_id}_{run_id}_02_After_QC.xlsx`). Use AJ’s saved manual decisions only. Keep approved and corrected final rows in the existing 32-column `expressreport` sheet. Keep rejected items with original details and recorded reasons in `Rejected`. Show unreviewed items in `Pending`. If AJ has not reviewed anything yet, show “QC pending” with no verified rows. Allow partial exports clearly labelled as incomplete.

Both downloads must use the same selected source, recording, run and range filters. Preserve the original tag ID across files so AJ can match rows. Include an ID mapping sheet for split, merge or manual additions without changing the original template. Include comparable start, end, duration, content type, placement, category, brand, product, sentiment and available transcript. Display times and durations as HH:MM:SS. Preserve blanks for unknown values. Identify unavailable historical raw data explicitly.

AJ will review the footage, approve or reject tags and compare the files himself. Do not make review decisions, generate reference labels, judge quality, calculate accuracy, submit anything to AI or run a new analysis. Leave the models, current tags, catalog and existing QC decisions untouched. No database reset or unrelated work.

Only check that the two download controls work and both workbooks open, using disposable test data if required. Report where AJ can find each button and any technical limitation. Do not alter AJ’s live data for testing.
