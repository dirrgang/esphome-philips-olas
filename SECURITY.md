# Security policy

Do not put Wi-Fi or API credentials, OTA passwords, fan addresses or check values, raw RF
captures, or unredacted logs in a public issue or pull request.

If the repository host offers private security advisories, use one to report a vulnerability.
Otherwise contact a maintainer privately through a channel they publish on their GitHub profile.
No security email address is asserted by this project.

The Olas radio protocol has no authentication: anyone in radio range who knows a fan's address
can control it, and timing recognition is not authentication. That is a property of the fan, not
a vulnerability of this project. If a credential was exposed, change it in your ESPHome
configuration and reinstall before collecting further logs.
