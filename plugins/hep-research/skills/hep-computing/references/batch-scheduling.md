# Batch scheduling: Slurm and HTCondor

How to run manifest-partitioned work (event generation, histogram filling, toys, systematic variations) on a Slurm
or HTCondor cluster with the same guarantees as the local engine: seeds from the manifest, write-once outputs, no
duplicate ever summed, bounded and explicit retries, a merge that needs every chunk exactly once.

Site notes: [CERN HTCondor from lxplus](batch-site-cern-htcondor.md) (documented facts and what HTCondor 24.12.16 did on
2026-10-10); [NSTCCore Slurm](batch-site-nstccore-slurm.md) (documented facts and what Slurm 24.05.1 did on 2026-10-10).

Code: `core/partition/` (engine, campaign, worker-side runner, normalized states) and the optional adapter
`adapters/batch-schedulers/` (`batch_campaign.py` CLI, `slurm_backend.py`, `htcondor_backend.py`, `batch_config.py`,
templates in `assets/`). Status: **demonstrated on synthetic data**. Both backends are tested against fake schedulers
(`tests/adapters/batch_shims/`); beyond that, each has run synthetic campaigns on one real site only (HTCondor
24.12.16 at CERN, Slurm 24.05.1 at NSTCCore, both 2026-10-10; see the site notes), and the tool facts below were
checked against the tools' documentation, with the rows those runs confirmed marked "observed" (see "Tool facts"; a
few formats are not stated there). Treat the first real run on your site as a pilot.

**Submission is unsandboxed execution.** The scheduler client runs outside the agent sandbox, and the job script runs
on worker nodes with the user's permissions, so submitting runs code the agent just wrote outside every boundary the
sandbox gives. Until a trusted submitter is qualified (one that runs only frozen bundles verified by full digest), use
`submit` and `resubmit` only in a disposable test environment, on synthetic data, with each submission explicitly
approved by the user from a configuration the user has reviewed. With protected data the agent prepares a bundle and a
trusted submitter outside the agent's reach submits it. In a protected project (one whose config carries `agent_policy`) the
plugin already refuses a real `submit`, `resubmit` or `cancel`, and `confirm`, `abandon`, `reset` and `clear-orphans`
(`protected.batch_needs_trusted_submitter`); `plan`, `freeze`, `status`, `reconcile`, `merge`, `report` and dry runs stay.

## When to batch, and when not

Batch it when the work splits into independent chunks whose results add up: event generation, filling histograms
over input files, pseudo-experiments for `hep-statistics`, systematic variations, one GPU training job per
configuration. Do not use this for:

- multi-stage pipelines with dependencies between stages (generate, reconstruct, fill, merge): use a workflow system
  or the scheduler's dependency features yourself; this adapter submits one stage;
- grid or experiment workload systems, Kubernetes or cloud batch services (out of scope);
- multi-node distributed training: `hep-ml`'s distributed-training reference owns that.

## The workflow

```
python3 batch_campaign.py check-config --config batch-config.json
python3 batch_campaign.py plan     --config batch-config.json --job toys --items 100000 --chunk-size 1000 --seed 42 \
        --cmd "'$(command -v python3)' '$PWD/worker/toy.py' --start {start} --stop {stop} --seed {seed} --out {out}"
python3 batch_campaign.py freeze   --config batch-config.json --worker-root ./worker   # bundle digest + approval request
python3 batch_campaign.py submit   --config batch-config.json --pilot            # dry run: shows the job files
python3 batch_campaign.py submit   --config batch-config.json --pilot --submit   # one chunk, to size the rest
python3 batch_campaign.py status   --config batch-config.json                    # one poll: elapsed, peak memory
python3 batch_campaign.py submit   --config batch-config.json --submit           # the remaining chunks
python3 batch_campaign.py watch    --config batch-config.json                    # needs monitor limits
python3 batch_campaign.py resubmit --config batch-config.json                    # dry run: decisions per chunk
python3 batch_campaign.py reset    --config batch-config.json --chunks c0042 --reason "input path fixed"
python3 batch_campaign.py merge    --config batch-config.json
python3 batch_campaign.py report   --config batch-config.json --out artifacts/toys-run.json --label synthetic
```

The script is `<plugin root>/adapters/batch-schedulers/batch_campaign.py`. Exit codes: 0 done, 1 incomplete
or blocked, 2 refused. `submit` and `resubmit` are dry runs without `--submit`; `cancel` needs `--approve-cancel`.

Only one command changes a campaign at a time: each holds a lock on `<campaign_dir>/.lock`, and a second one is refused
(`campaign.locked`) instead of racing it. `submit` records its attempts and a submission tag (the job name,
`hepr-<campaign uid>-<submission>`) before it calls the scheduler. Every scheduler call has a timeout
(`scheduler_timeout_s`, default 120 s). Only a client that could not start is recorded as `not-submitted`. If the call
is interrupted, times out, or ends without job IDs, the scheduler may have accepted the jobs: the submission stays
unconfirmed and nothing is submitted again until a person runs `reconcile --submission S` (the jobs listed under the
tag) and then `confirm --submission S --jobs ATTEMPT=JOB ...` with job IDs from that list (others are refused), or
`abandon --submission S --reason TEXT` when it lists none (recorded as `abandoned`, which does not prove nothing runs;
those chunks then need `reset` before `resubmit`). `cancel` records each command's exit and also targets jobs found
under the tag of unconfirmed or abandoned submissions; a job counts as cancelled only when a later `status` observes
it (`termination_observed`), and an orphan job stays in `resource_risk` until a person checks the scheduler. Review a dry run, then pass its `plan_digest` with `--plan-digest` so the submission
runs exactly the reviewed job files.

Scheduler clients and jobs get an allow-listed environment (PATH, HOME, user, locale, TMPDIR, SLURM_CONF,
CONDOR_CONFIG, plus names in `env_passthrough`, never credentials); Slurm jobs use `--export=NONE` and HTCondor jobs
`getenv = false`, so set `worker_python` to an absolute interpreter path. Configuration strings are single-line and
names use a strict character set; collection never follows symbolic links; `merge` refuses chunk files that
`collect` did not record.
Ask the user before every command that submits, cancels or writes to a shared area, each time; approval does not make
submission sandboxed (see above).

## Configuration: site facts come from the user

One JSON file per campaign, in the user's project (never in the plugin). Required: `backend`, `campaign_dir`,
`resources`; for Slurm `slurm.partition` and `resources.time_limit`; for HTCondor `htcondor.universe`,
`htcondor.file_transfer` and, for the container universe, `htcondor.container_image`. Unknown keys are refused.
Never fill in a partition, account, QoS, pool requirement, memory or time limit, GPU type or file-system path the
user did not give: ask, or point them to their site's documentation. The shipped example
(`assets/batch-config.example.json`) holds only placeholders and validates only with `--example`; it has a `slurm`
and an `htcondor` section: keep the chosen backend's section, delete the other, and replace every placeholder.
For HTCondor `resources.time_limit` is optional: it sizes `limits.max_core_hours` and must agree with a `MaxRuntime`
site attribute; the scheduler's own limit comes from `htcondor.site_attributes` (a map of ClassAd attribute to
string, integer or boolean, written as `+Name = value` lines: at CERN `JobFlavour`, `MaxRuntime`, `WantOS`).
`htcondor.schedd` binds the campaign to one schedd (a host name, or `caller` for the shell's `_condor_SCHEDD_HOST`,
which the allow-listed environment would otherwise drop): the name is recorded with each submission and passed as
`-name` to every later `condor_q`, `condor_history` and `condor_rm`, so a later change of the site's mapping (for
example CERN's `myschedd bump`) cannot make the campaign's jobs look lost. Pick the schedd adaptively before
submitting if your site offers it; the adapter never chooses one itself.

`slurm.exclude_nodes` (optional) keeps a campaign's jobs off named nodes, for example one whose file-system client
has been seen to fail: a list of at most 8 distinct node names (letters, digits and inner hyphens; no dots, brackets
or commas, so no host-list expressions), rendered as one `#SBATCH --exclude=a,b` line when the list is non-empty.
Name only nodes for which you have evidence of a fault, and tell the site's administrators; the adapter never adds a
node itself. With `--partition-nodes FILE` (any command; a site file
`{"format": "batch-partition-nodes/1", "partitions": {"<partition>": ["<node>", ...]}}` in your project, for example
from `sinfo -h -N -p <partition> -o %N`), a name that is not a node of the campaign's partition is refused; a
partition the file does not list is checked by the name pattern only. A configuration without the key renders,
hashes and digests exactly as before the key existed (`tests/adapters/test_batch_slurm.py` pins this); with it, the
configuration hash and, when the list is non-empty, the `plan_digest` change, so a campaign that adds it is a new
freeze and a new approval request.

## Checking what a Slurm cluster can give you

Before the user chooses `slurm.partition` and the resources, look at the cluster as it is now, with read-only
commands on the login node, and show them the picture with its time stamp: it holds for minutes, not days (partitions,
priority tiers and node states change), so record the commands, never the numbers. The plugin never picks a
partition itself. The pitfalls below were each met on Slurm 24.05.1 ([NSTCCore](batch-site-nstccore-slurm.md)).

1. **Capacity per partition:** `sinfo -o "%P %a %l %D %C"` (`%C` = CPUs allocated/idle/other/total). Partitions
   often share one set of nodes with different time limits and priority tiers: never add their idle CPUs together;
   group them by node set (`sinfo -o "%P %N"`).
2. **Queue pressure:** `squeue -h -t PD -p <partition> -o %r | sort | uniq -c`. `Priority`: jobs ahead of yours;
   `Resources`: waiting for nodes; "reserved for jobs in higher priority partitions": a lower-tier partition on shared
   nodes is starved. Pending counts are no wait estimate either: a long queue may belong to one or two users with
   lower priority than yours, or to requests that do not fit where yours does.
3. **GPUs you can actually use:** a free GPU needs free CPUs and memory on the same node. Per node compare
   `gres/gpu` in `AllocTRES` with `CfgTRES`, and `CPUAlloc` with `CPUTot` (`scontrol show node <node>`): a node with
   free GPUs but no free core gives you none. Where allocation is per core on hyper-threaded nodes, each CPU you
   ask for costs a whole core.
4. **Access and limits:** `scontrol show partition <p>` (`AllowAccounts`, `AllowGroups`, `AllowQos`, the partition
   `QoS`, `MaxTime`) and `sacctmgr show qos <q> format=Name,MinTRESPerJob,MaxTRESPerJob,MaxTRESPerUser,MaxWall,Flags`.
   An idle partition is often reserved for other accounts, or has a minimum or maximum GPU count per job. The
   partition QoS imposes its limits, but the job's own QoS (`sacct` `QOS`) stays the association's.
5. **Is the request admissible:** `sbatch --test-only <script>` checks access and limits without submitting ("Invalid
   account or account/partition combination specified" is an immediate refusal). Its start time is not a wait
   estimate: it can predict an immediate start on a partition whose free cores are held for a higher priority tier.
6. **Your standing:** `sshare -u $USER -U -l` (`FairShare`, `LevelFS`) and `sprio -w` (weights). Where fair share
   dominates priority (Fair Tree), any usage at all moves a new user from the top rank down among users with usage.
7. **Confirm with one tiny job** on the chosen partition, approved like any submission: the hardware, the driver,
   and what the job is actually given (`SLURM_CPUS_ON_NODE`, `SLURM_MEM_PER_CPU`, `CUDA_VISIBLE_DEVICES`). For a GPU,
   compile and run a small kernel rather than trusting `nvidia-smi -L` alone. Then the pilot chunk sizes the rest.

## Slurm and HTCondor side by side

| Topic | Slurm (adapter behavior) | HTCondor (adapter behavior) |
|---|---|---|
| Many chunks | one job array per submission, `--array=0-(n-1)%throttle`; the array index reaches a chunk only through `map.json` | one cluster per submission, `queue chunk_id, attempt_id from items.txt`; each process gets its IDs as item data |
| Files | shared file system: the runner writes into `outputs/<chunk>/` | `file_transfer: shared-filesystem` as Slurm, or `transfer`: the job writes in its scratch directory and `transfer_output_remaps` brings `<attempt>.json` and `<attempt>.meta.json` back into `outputs/<chunk>/` |
| Scheduler restarts | `--no-requeue`; if the site still requeues, `sacct --duplicates` shows earlier records and each counts as an attempt | eviction restarts the job; every extra execute event counts as an attempt; output is transferred only on exit |
| Observing | accounting (`sacct`), else queue (`squeue`) plus the runner's meta files, marked `queue+outputs` | the job event log (survives the queue), confirmed with `condor_q` / `condor_history -json` |
| Held jobs | `REQUEUE_HOLD` maps to held | event 012 with reason and code; never released by the plugin |
| Exit status | `ExitCode` as `exit:signal` | terminated event: return value or signal |
| Resources | `--cpus-per-task`, `--mem=<n>M`, `--time`, `--gpus`, `--tmp`, `--constraint`, `--gres`; `--exclude` from `slurm.exclude_nodes` | `request_cpus`, `request_memory = <n>MB`, `request_disk = <n>MB`, `request_gpus`, `requirements`, `+Name = value` from `site_attributes` (the run-time limit lives here) |
| Scheduler instance | the cluster's controller | `-name <schedd>` on every call when `htcondor.schedd` is set, recorded per submission in `schedd.txt` |
| Containers | run the container inside your command | `universe = container`, `container_image` |
| Throttle | `%M` in the array range | `max_materialize` |

Normalized states: `planned, queued, running, done, failed, timeout, out-of-memory, preempted-or-evicted,
node-failure, held, cancelled, lost, unknown`. A native state the adapter does not know is `unknown`, never success.

## Sizing

- Submit a pilot chunk first; `status` reports its elapsed time and peak memory. Set `time_limit` and `memory_mb`
  from it with headroom you can justify (for example the pilot value plus the spread you expect between chunks).
  The plugin never raises a request on its own.
- Peak memory from Slurm accounting (`MaxRSS`) is sampled every `JobAcctGatherFrequency` seconds: a pilot shorter
  than that interval under-reports it (observed: 44 K for 3 s tasks at a 15 s interval). Let the pilot run well past
  the interval, or measure the peak inside the worker.
- Chunk count: keep each chunk long enough that scheduling overhead is small, and the array or queue within your
  site's limits (maximum array size, jobs per user): these are site facts; ask, never assume.
- Throttle so the shared file system and the scheduler are not flooded.
- Heavy work never runs on login nodes; only `plan`, `check-config`, `status` and `merge` belong there.

## The plugin's rules applied

- **Seeds** come from the manifest, never from a job ID or array index (those change on resubmission).
- **Write-once:** the runner links its output into place without overwriting; a second execution of the same attempt
  writes `<attempt>.rerun-<k>.json`. Collection ingests the first valid output by attempt order into
  `chunks/<chunk>.json`; every other valid output is a duplicate, recorded and never summed. Invalid outputs (another
  manifest, unknown attempt, wrong range or seed, non-finite numbers, truncated files) go to `quarantine/` with a reason.
- **Bounded retries:** nothing is resubmitted without `max_attempts`. Preemption, node failure and lost jobs may be
  resubmitted within it; timeouts and out-of-memory only after the resource request changed (the change is recorded
  in the attempt); failed, held, cancelled and unknown chunks only after `reset` with a reason. Two identical failure
  signatures (state, exit code, signal, hold code; never host or time) in a row stop the chunk, across resets.
- **Limits:** an optional `limits` section (`max_submissions`, `max_total_jobs`, `max_concurrent_jobs`,
  `max_core_hours`, `max_gpu_hours`, `max_resets_per_chunk`, `alloc_cpu_factor`) holds the site's and allocation's values; ask for them, never assume. A
  submission or reset that would exceed one is refused. Unknown and abandoned jobs count as used and as running: an
  unknown job until a poll sees it end, and either kind until a person runs `clear-orphans --submission S --reason
  TEXT`, which succeeds only when every job the scheduler lists under the submission's tag has ended (a lost job may
  wait in the queue for any time, so a walltime does not bound it). Without `time_limit` core-hours are unbounded, so
  `max_core_hours` refuses. Every attempt has a global identity `<campaign_uid>:<attempt_id>`. Core-hours are CPUs times
  elapsed time (or the walltime limit while the end is unobserved). On Slurm the CPUs are those the scheduler
  allocated (`AllocCPUS`): where a site allocates and bills more than requested (whole cores on hyper-threaded GPU
  nodes: 1 CPU became 2, observed on Slurm 24.05.1) the usage shows it. New jobs, and attempts with no allocation
  seen yet (a queued Slurm task reports none), count requested CPUs times `alloc_cpu_factor`: the larger of
  `limits.alloc_cpu_factor`, which the site's documentation gives (allocated per requested CPU, at least 1), and the
  largest allocated/requested ratio seen so far in the campaign; 1 without either. Set it for such partitions, or the
  first submission is projected at the requested CPUs. HTCondor attempts count requested CPUs times the configured
  factor. GPU-hours (`max_gpu_hours`) are GPUs times the same time: on Slurm the GPUs allocated (`gres/gpu` in
  `AllocTRES`) once a job is polled, else `resources.gpus`; GPUs are allocated as requested (1 for 1 on Slurm
  24.05.1), so there is no factor. An attempt without GPUs counts 0, so CPU-only work, even without `time_limit`, is
  never refused by `max_gpu_hours`; with GPUs and no `time_limit` the use is unbounded and it refuses. HTCondor
  attempts count requested GPUs.
- **Frozen bundles:** `freeze` lists, with full SHA-256, the campaign's manifest, spec and runner, every file under
  `--worker-root`, the interpreter the command names, an `--env-lock` file and the container image (pinned by digest;
  a tag is refused), with the data exposure known then, and writes an approval request. It approves nothing. The
  command follows a closed grammar: an absolute interpreter, then the absolute path of a bundled worker script (no
  `-m` or `-c`; no launcher such as `env`, `nice` or `nohup` as the interpreter, also through a link), then only
  flags, `--name=value`, single placeholders, numbers, plain ASCII words (no `/`, `.`, `~`, `$` or braces) and
  absolute paths to bundled worker files (not links, no braces); a worker's `#!` line must name one absolute
  interpreter without arguments, which is hashed too; an interpreter may not itself be a `#!` script; keep the worker
  code in its own folder, outside the campaign directory. A named path that later resolves elsewhere is a change.
  `submit --bundle DIGEST` (and `resubmit`) re-hashes the bundle and is refused when anything changed since freezing
  or the bundle belongs to another campaign; freeze again and have the new bundle approved. A changed configuration
with the same files is a new approval request under the same digest: `freeze` writes it as its own write-once file
(`<digest>-<request id>.json`, never overwriting the earlier request) and `submit --bundle` picks the request frozen
with the configuration in force (refused as `bundle.request_differs` when none was). The files stay editable;
  running approved bytes is the trusted submitter's job.
- **A scheduler's success is not a result:** a job reported complete without a valid output is `lost`.
- **Held jobs need a person.** `watch` stops early on held, unknown or stopped chunks, and as soon as nothing is
  queued or running (`nothing-active` when planned chunks were never submitted, as after a pilot).
- **Polling etiquette:** `status` polls once. `watch` needs `monitor.poll_interval_s` (at least 60) and
  `monitor.max_polls` or `monitor.deadline_s`; it stops when everything is done, when nothing is queued or running, early on problems or on
  the same poll error twice, and at its limit it reports `incomplete`. It never resubmits.
- **Logs are outputs.** Job stdout and stderr (`*.stdout.log`, `*.stderr.log`), event logs and job files live under
  `campaign_dir/submissions/`. From a blinded analysis they return through the same release and scanning rules as
  every other output: scanning against real sealed values is done by the data custodian or by a person outside the
  agent session (an agent runs `scripts/audit_blinded_outputs.py scan` only with synthetic sentinels), and a passing
  scan never authorizes sharing.
- **No credentials.** The adapter reads, stores and passes no passwords, tokens or grid proxies. Scheduler CLIs and
  jobs still inherit the user's environment today, so keep tokens and agent sockets out of it; with protected data,
  scheduler credentials must be unreachable from the sandbox and the trusted submitter verifies full digests of the
  runner and spec (the campaign copies are agent-writable).
- **Provenance:** `report` writes a `computational-run` artifact with input hashes, the queried scheduler version,
  the exact submit commands, the config and its hash, per-attempt records in `environment.execution`, seeds,
  per-chunk and merged output hashes, and per-attempt elapsed time and peak memory. An incomplete campaign is labeled
  `failed` with a non-zero exit status. A complete merge says nothing about physics correctness.

## Consumers and handoffs

- `hep-statistics` toy campaigns: a dropped chunk can bias a coverage study the same way dropped failed fits do. Merge
  only complete campaigns, or report the missing chunks with the result; never rescale a partial merge silently.
- `hep-ml` single-node GPU training: one job per configuration with `gpus` in the resources; the model, its
  training and its validation stay with `hep-ml`. `resources.gpus` renders `#SBATCH --gpus=N` (accepted as
  `gres/gpu=N` on Slurm 24.05.1); a site that requires another form takes it in `slurm.gres` instead. Use a
  `worker_python` with a torch build compiled for the partition's GPUs (`check_pytorch_env.py` exits 3 otherwise),
  and give the chunk result an additive device counter (for example `on_cuda: 1`): the merged value then proves how
  many chunks really ran on a GPU, since a worker that silently falls back to the CPU still exits 0.

## Worked walkthrough (reproduced by `examples/batch-partition/`)

The T21 synthetic job (200,000 events, 10 chunks of 20,000) runs on both fake schedulers with injected faults.
`output/results.json` records, for each backend: the dry run made no scheduler call; c0001 ran twice and was
collected once (1 duplicate); with no `max_attempts` nothing was resubmitted (c0003 and c0004 blocked); with
`max_attempts: 3` and `memory_mb` 1000 → 2000, c0003 was resubmitted with the change recorded (HTCondor: after a
reset, because it was held); c0004 failed with exit code 3 twice and stopped (`stopped-repeated-failure`), resubmit
refused it until a reset after the fix; the merge then equals the local single-run merge exactly; the artifact
validates with status `synthetic, unvalidated`; the logs pass the blinding audit.

## Tool facts

Every option, field, state code and output format the backends emit or parse, checked on 2026-10-03 against the
official documentation: Slurm 26.05 (slurm.schedmd.com: sbatch, sacct, squeue, scancel, job arrays) and HTCondor
Manual 25.13.2 (htcondor.readthedocs.io: condor_submit, Job Description Language, job event log codes, job ClassAd
attributes, condor_q, condor_history, managing a job). The fake schedulers follow these formats; rows marked
"observed" were later confirmed on a real HTCondor 24.12.16 or Slurm 24.05.1 run (2026-10-10). "Documented" means the page states it; "not stated" means the page does not say it either way, so
confirm it on a real run of the version you use before relying on it.

| Fact used | Where | Status (2026-10-03) |
|---|---|---|
| `sbatch --parsable` prints `jobid[;cluster]` | Slurm submit | documented (job ID and cluster name, separated by a semicolon); observed on Slurm 24.05.1 (NSTCCore, 2026-10-10): the job ID alone on a single cluster |
| `--array=A-B%M` (throttle `%M`), `--no-requeue`, `--output`/`--error` with `%A` and `%a`, `--partition`, `--account`, `--qos`, `--constraint`, `--gres`, `--exclude=<node list>`, `--time`, `--cpus-per-task`, `--mem=<n>M`, `--gpus`, `--tmp`, `--job-name`; `SLURM_ARRAY_TASK_ID` in the job | Slurm template | documented (`--mem` default unit MiB, suffix K/M/G/T; `--exclude` takes a node name list, added after this check and not yet observed in a run); observed on Slurm 24.05.1 (NSTCCore, 2026-10-10): the rendered script with `--array=0-8%4`, `--no-requeue`, `--export=NONE`, `--partition`, `--account`, `--time`, `--cpus-per-task`, `--mem=200M` and `%A_%a` log names was accepted and ran; at most 4 tasks ran at once |
| `sacct --duplicates --parsable2 --noheader --format=JobID,State,ExitCode,Elapsed,MaxRSS,NodeList,AllocCPUS,AllocTRES,DerivedExitCode` (a `COMPLETED 0:0` job row with a nonzero `DerivedExitCode`, a failed `srun` step, is `failed` with reason `derived-exit`; see the [site notes](batch-site-nstccore-slurm.md); 8-field output recorded earlier is still parsed); array tasks `<job>_<task>`; `.batch` step; `ExitCode` as `exit:signal`; Elapsed `[DD-[HH:]]MM:SS`; MaxRSS with an optional unit letter; State followed by `+` when truncated (for example who cancelled) | Slurm poll | documented; the parser accepts both `MM:SS` and `D-HH:MM:SS`; observed on Slurm 24.05.1 (NSTCCore, 2026-10-10): `<job>_<task>` and `.batch` rows, `0:0`, `00:00:05`, MaxRSS such as `18760K`, `CANCELLED by <uid>`; MaxRSS is sampled (`JobAcctGatherFrequency`), so a job shorter than the interval reports far below its peak; `AllocCPUS` 2 for a 1-CPU job on a V100 node, 1 on a CPU node (2026-10-11); `AllocTRES` `billing=2,cpu=2,gres/gpu=1,mem=8000M,node=1` for that 1-GPU job and no `gres/gpu` entry for the CPU job, empty while pending (typed `gres/gpu:<type>=N` entries repeat the count and are not added) |
| Pending array ranges shown as `<job>_[a-b%m]` in sacct | Slurm poll | not stated (squeue documents a combined line "using a regular expression"); parsed if present |
| State codes: the adapter maps PENDING, CONFIGURING, REQUEUED, REQUEUE_FED, RUNNING, COMPLETING, STAGE_OUT, RESIZING, SIGNALING, COMPLETED, FAILED, TIMEOUT, OUT_OF_MEMORY, CANCELLED, NODE_FAIL, BOOT_FAIL, PREEMPTED, REQUEUE_HOLD, SPECIAL_EXIT, RESV_DEL_HOLD, DEADLINE, REVOKED; SUSPENDED and STOPPED map to `unknown` (a person decides) | Slurm state map | documented (squeue 26.05 table); RESV_DEL_HOLD, SIGNALING, DEADLINE, REVOKED, SUSPENDED and STOPPED were added after this check |
| `squeue --jobs=<ids> --array --noheader --format=%i\|%T` | Slurm fallback | documented (`%i` is `<base_job_id>_<index>` for arrays, `%T` the long state) |
| `scancel <job>_<task>`; `scancel --version` | Slurm cancel | documented |
| `scontrol show config` prints `MaxArraySize = N`; array indices must be below N (default 1001) | Slurm submit preflight | documented (slurm.conf `MaxArraySize`: "the maximum job array task index value will be one less than MaxArraySize"); the adapter refuses a larger array before `sbatch` (`slurm.array.too_large`) and lets `sbatch` decide when `scontrol` is not readable; observed `MaxArraySize 20000` on NSTCCore ([site notes](batch-site-nstccore-slurm.md)) |
| `sbatch --version` | Slurm provenance | not stated on the sbatch page (scancel documents `-V, --version`); observed on Slurm 24.05.1: prints `slurm 24.05.1` |
| Submit description: `universe` (vanilla, container), `executable`, `transfer_executable`, `arguments`, `log`, `output`, `error`, `should_transfer_files`, `when_to_transfer_output = ON_EXIT`, `transfer_input_files`, `transfer_output_remaps = "a = b; c = d"`, `request_cpus`, `request_memory`/`request_disk` with an `MB` suffix, `request_gpus`, `max_materialize`, `queue a, b from file` (each line split on commas and/or spaces); macros `$(name)` | HTCondor template | documented (`request_disk` default unit is KiB, so the explicit `MB` suffix matters) |
| `container_image` | HTCondor template | not stated in the page excerpt read (the container universe is documented) |
| No automatic retry by default (`max_retries` unset, `on_exit_remove` default True, `periodic_release` default False) | HTCondor template | documented; an evicted job still restarts, which `NumJobStarts` counts |
| `condor_submit -terse` prints `<cluster>.<first> - <cluster>.<last>` | HTCondor submit | partly: "display JobId ranges only"; observed on HTCondor 24.12.16 (CERN, 2026-10-10): `15004467.0 - 15004467.9`, one line |
| `condor_submit` exit 1 with "Failed to process job credential requests ... BAILING OUT" (credential step) or "ERROR: Failed to commit job submission into the queue." (rejected transaction): no cluster was created | HTCondor submit (refusal) | observed on HTCondor 24.12.16 (CERN, 2026-10-10): both before any cluster ID; a later `condor_submit` succeeded |
| `-name <schedd>` selects the schedd for `condor_submit`, `condor_q`, `condor_history`, `condor_rm` | HTCondor, all calls | documented (condor_q, condor_history, condor_rm pages); `condor_submit -name` documented |
| Job event log: three-digit code, `(cluster.proc.subproc)`, date and time, text; codes 000 submit, 001 execute, 002 executable error, 004 evicted, 005 terminated, 007 shadow exception, 009 aborted, 010 suspended, 011 unsuspended, 012 held, 013 released; 002 is mapped to `failed` with reason `executable-error` (the job never ran), with no `condor_q` fallback | HTCondor poll | documented |
| Event separator `...`; termination lines `(1) Normal termination (return value N)` / `(0) Abnormal termination (signal N)`; `Memory (MB)` usage line; held event `Code N Subcode M` | HTCondor poll | observed on HTCondor 24.12.16 (CERN, 2026-10-10): separator `...`; `005 Job terminated.` then `(1) Normal termination (return value 3)`; `012 Job was held.` with the reason line then `Code 12 Subcode 2`; `009 Job was aborted.` with `via condor_rm (by user ...)` or `Job removed by SYSTEM_PERIODIC_REMOVE due to wall time exceeded allowed max.`; `004 Job was evicted. Code 1008 Subcode 0` after `022`/`024` disconnect events; `Memory (MB)` appears in the `Partitionable Resources` table |
| `condor_q` / `condor_history <cluster> -json -attributes ...`; JobStatus 1 idle, 2 running, 3 removing, 4 completed, 5 held, 6 transferring output (marked "not used"), 7 suspended (mapped to `unknown`); ExitCode, ExitBySignal, ExitSignal, HoldReason, HoldReasonCode, HoldReasonSubCode, NumJobStarts | HTCondor fallback | documented |
| `condor_rm <cluster>.<proc>`; `condor_version` | HTCondor cancel; provenance | documented (condor_rm page 25.14.1) |

<a id="naming-n6"></a>
### Naming: batch jobs, workflow rules and chunks (N6)
- **Extractor:** `extract_names.py --surface N6` (hep-computing; inputs: Snakemake rules and log patterns, Slurm `--job-name` and `--output`/`--error`, HTCondor `batch_name` and `log`/`output`/`error`, `run_workflow.py` step ids, partition chunk ids)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N6: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `job` | C1 | — | matrix |
| `log_pattern` | C3 | — | matrix |
| `chunk` | C1 | — | matrix |

<!-- /naming-kinds:N6 -->

- **The name must say:** the step of the analysis the job runs (`skim_2018`, `fit_asimov`); a log pattern keeps the fields the recovery tools parse (cluster, process, attempt)
- **Rename policy:** matrix; a log pattern is C3: `local_partition.py` and the scheduler adapters read it back
- **Rules:** see the registry for surface N6 (`naming.common.*`, `naming.n6.*`, `naming.cross.*`)
- **Good / bad:** `skim_dimuon_2018`, `logs/$(Cluster).$(Process).log` / `job1`, `test`

Procedure, levels and report: [semantic naming charter](semantic-naming.md).
