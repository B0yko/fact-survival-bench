# Security

fact-survival reads HTML and Markdown files and, in `check` mode, fetches one URL you give it. It runs Mozilla
Readability.js under Node.js through the MCP fetch server's own subprocess handling, with that package's time and
memory limits. `agent` runs the command you pass it,
split into arguments and run without a shell; run only commands you trust.

Use trusted URLs for `check`. The client follows redirects and can reach hosts on your network. Do not expose it as a public URL fetcher. A site may receive separate Markdown and HTML requests. The offline checks use files on disk and need no live URL.

Treat agent output, URLs and extracted Markdown as untrusted text. Commands and URLs appear in terminal output. Avoid credentials in arguments and query strings. The facts loader rejects duplicate mapping keys but is not a resource sandbox for arbitrary YAML.

To report a vulnerability, use GitHub's private vulnerability reporting on this repository (Security tab, "Report a
vulnerability"). Please do not open a public issue for it.
