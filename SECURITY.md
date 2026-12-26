# Security

fact-survival reads HTML and Markdown files and, in `check` mode, fetches one URL you give it. It runs Mozilla
Readability.js under Node.js through the MCP fetch server's own subprocess handling, with that package's time and
memory limits. `agent` runs the command you pass it,
split into arguments and run without a shell; run only commands you trust.

To report a vulnerability, use GitHub's private vulnerability reporting on this repository (Security tab, "Report a
vulnerability"). Please do not open a public issue for it.
