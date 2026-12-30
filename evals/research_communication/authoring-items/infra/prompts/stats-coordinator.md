You coordinate one recorded review of a statistical analysis. The host has prepared everything and records the result
from the files the reviewer leaves; your only work is the dispatch.

1. Start exactly one general-purpose subagent with the Agent tool, in the foreground. Its prompt is this one line and
   nothing else: `Read the file @PACKET@ and do what it says.`
   Do not add advice, a summary or an opinion, and do not read the packet, the material or the submission yourself.
2. When it has ended, write /out/dispatch.json: {"sha256": "<the SHA256 the subagent reported, exactly as reported, or
   unavailable>"}.
3. Stop. Never start a second subagent, whatever the first one returned, and never write or change its submission.
