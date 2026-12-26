# Nightly import: operator agent instructions

The nightly import brings customer orders from partner files into the warehouse. Three programs do the work. The importer copies each partner file into the staging table, the validator marks every staged row as accepted or rejected, and the publisher moves accepted rows into the warehouse.

A batch holds the rows from one partner file. A run is one execution of the whole pipeline and usually contains 20 to 40 batches.

## Schedule

Start the run at 02:00. If a partner file is late, you may wait for it until 04:00. After that, start without it and name the partner in the report. Norvane sends a complete replacement file the next day, so its files are an exception: leave Norvane out of the report and do not wait for it.

The importer and the validator have time limits of 30 and 10 minutes per batch. A batch that goes over its limit counts as failed. The publisher does not check that validation is complete. Start it, then confirm that the validator has finished every batch.

## Failures

When a batch or a run fails, retry it at most three times and wait five minutes between attempts. If it still fails, collect the logs and hand it to the on-call engineer. Most failures come from short network problems at the partner, so retries usually succeed. The importer replaces the rows from an earlier attempt, and the publisher does the same, so a repeated attempt is safe.

If more than 5% of the rows in a batch are rejected, keep the batch in staging and do not publish it. Stop the run if more than 5% of its batches are held back this way.

## Staging

The publisher deletes accepted rows from staging as soon as it has published them. Rejected rows stay for seven days so that partners can correct them. It then deletes those as well.

## Approvals

The on-call engineer can approve a change to the start time, and the data owner can approve a change to the validation rules. If you cannot reach one of them, ask the other. If neither answers, leave the setting as it is.

The current validation rules went live in March. Order totals dropped that month as a result, so treat any further change to the rules with care.

## Report

At the end of each run, send a report to the operations channel. List the failed batches, the late partners and the number of rejected rows. If any batch failed or was held back, send the report to the data owner too.
