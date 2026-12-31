# Security

## Report a problem

Please report security problems privately: on this repository's **Security** tab, choose **Report a vulnerability**. Don't open a
public issue. Say what someone could do with it and how to reproduce it. This is a one-person project, so an answer can take a few days.

Only the newest release gets fixes.

## What to expect from the plugin

- It works with your account. The agents run commands on your computer and use your `gh` sign-in, within the permissions you give
  Claude Code.
- It runs code from the pull requests it checks: your tests, your build and the commands in `docs/process/process.json`. Look at a
  stranger's pull request yourself before you have it reviewed or merged.
- Its merge check counts only reviews by people with write access. Protect your main branch on GitHub too, because the check runs only
  when it is used.
- The leaked-secret check finds common kinds of keys and tokens, not all of them. Turn on GitHub's secret scanning and push protection
  as well.
- The hook that keeps the reviewer agent from changing git or GitHub stops mistakes and plain attempts. It is not a sandbox.
