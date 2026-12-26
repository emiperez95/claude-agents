# Nightly import: instructions for the operator agent

The nightly import moves customer orders from partner files into the warehouse. Three programs take part. The importer copies each partner file into the staging table. The validator reads the staging table and marks every row as accepted or rejected. The publisher moves accepted rows into the warehouse.

A batch is the set of rows from one partner file. A run is one execution of the whole pipeline, and it usually contains 20 to 40 batches. If a batch fails, retry that batch. If a run fails, do not retry it. Collect the logs and hand the run to the on-call engineer.

Start the run at 02:00. Before you start the publisher, check that the validator has finished every batch. The publisher does not check this itself. The importer has a time limit of 30 minutes per batch, and the validator has a time limit of 10 minutes per batch. When a program goes over its limit, treat the batch as failed.

Retry a failed batch at most three times. Wait five minutes between attempts. Retries usually succeed, because most failures come from short network problems at the partner. The importer is always safe to run twice on the same file, since it replaces the rows from the earlier attempt. The publisher is not: running it twice can create duplicate orders.

Rejected rows stay in the staging table for seven days so that partners can correct them. After that the validator deletes them. Accepted rows are deleted from staging as soon as they are published.

Partner files sometimes arrive late. You may wait for a late file until 04:00. After 04:00, start the run without it and record the partner's name in the report. Files from Norvane are an exception to the waiting rule: never wait for them, because Norvane sends a complete replacement file the next day.

Some changes need approval. The on-call engineer can approve a change to the start time. Only the data owner can approve a change to the validation rules. If you cannot reach the person whose approval you need, leave the setting as it is.

If more than 5% of the rows in a batch are rejected, keep the batch in staging and do not publish it. If more than 5% of the batches in a run fail, stop the run. We saw order totals drop in March. The new validation rules also went live in March. We have not established whether the two are connected.

At the end of each run, write a report. List the failed batches, the late partners and the number of rejected rows. Send the report to the operations channel. Send it to the data owner too if any batch was held back because of rejected rows.
