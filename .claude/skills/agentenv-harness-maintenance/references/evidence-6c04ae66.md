$ docker run --rm --network none agentenv-plugins-test bash -c 'timeout 60 opencode run --standalone --print-logs --log-level debug "hi" 2>&1 | grep -iE "plugin|superpowers|skill" | head -15'
timestamp=2026-11-30T21:21:34.096Z level=INFO run=5454ea87 msg="loading plugin" id=superpowers@git+https://github.com/obra/superpowers.git entrypoint=file:///home/agent/.cache/opencode/npm/git-superpowers-0958a5557860/[REDACTED:pii:credit_card]/node_modules/superpowers/.opencode/plugins/superpowers.js http.span=23 role=server
ID  VERSION  SOURCE
-   local    /home/agent/.config/opencode/statusline-plugin
(opencode plugin list output shows no superpowers entry)