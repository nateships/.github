# .github

Default community health files for all `nateships` repositories. A repository that has its own copy of a file overrides the default.

| File | Effect |
|---|---|
| `.github/FUNDING.yml` | Sponsor button on every public repo |
| `SECURITY.md` | Security policy on the Security tab |
| `SUPPORT.md` | Support link on the new-issue page |
| `CONTRIBUTING.md` | Contributing link on new issues and pull requests |
| `.github/ISSUE_TEMPLATE/` | Bug and feature forms, blank issues allowed |

## Profile

[The profile](https://github.com/nateships) uses the pixel-art desk from [nateships.dev](https://nateships.dev/). The CRT cycles through the three featured apps while Emma watches the skyline. The scene loops every 20 seconds. With reduced motion enabled, it stays at sunset.

Each building shows one calendar month. Its height and the number above it show the sum of GitHub’s daily contribution counts for that month. The date range ends today, so the last month is still in progress. On phones the same twelve months wrap onto two rows with a shared scale.

The streak counts consecutive days with at least one contribution on the public GitHub calendar. Today counts once it has activity. Until then, the streak can run through yesterday. The build uses UTC dates and checks earlier calendar pages when a streak starts before the chart.

Featured apps are sorted by GitHub stars, highest first. Ties follow the order in `APPS`. Each row includes the star count and primary language. The [hemodiff README](https://github.com/nateships/hemodiff#readme) identifies Blood as the implementation language, so the profile overrides GitHub’s JavaScript label for this app. More projects keep their listed order.

The [profile workflow](.github/workflows/profile.yml) uses the repository’s built-in token to fetch the public calendar, releases, languages and star counts every six hours. It never needs a personal token. If GitHub returns incomplete data the build stops before writing any images.

### Editing the profile

- Edit [desk.svg](profile/art/desk.svg) alongside its two WebP backgrounds. The build embeds them so GitHub can render each SVG as a single image without JavaScript or external requests.
- Edit `APPS` or `MORE` in [build.py](profile/build.py). Each entry provides the repository, display name, icon, two short lines of copy and whether to show a release tag. The desktop layout joins the two lines.
- Run `python3 -B -m unittest discover -s profile` offline. The workflow runs `python3 profile/build.py` on merge to regenerate [profile/README.md](profile/README.md) and the desktop and phone pictures under `profile/assets/`.
