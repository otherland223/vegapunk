#!/bin/bash
# The web page: the start page, and the requirements in the folder requirements. Usage: docs/site/build.sh FOLDER   (needs uv)
set -euo pipefail
cd "$(dirname "$0")/../.."; out=$(realpath -m "$1")
docs/requirements/render.sh "$out/requirements"
mkdir -p "$out/img"; cp docs/site/index.html "$out/"
cp assets/{vegapunk-icon.svg,og.png,core-and-teams.svg,core-and-teams-phone.svg,risk-levels.svg,risk-levels-phone.svg,page-overview-light.png,page-overview-dark.png,page-overview-phone-light.png,page-overview-phone-dark.png,page-plan-light.png,page-plan-dark.png,page-plan-phone-light.png,page-plan-phone-dark.png,page-question-light.png,page-question-phone-light.png,page-question-dark.png,page-question-phone-dark.png,page-interview-light.png,page-interview-dark.png,page-interview-phone-light.png,page-interview-phone-dark.png} cp/static/fonts/bricolage-grotesque-{wght.woff2,OFL.txt} "$out/img/"
for l in $(grep -oE "((src|srcset|href)=\"[^\"#]+\"|url\([^)]+\))" "$out/index.html" | sed -E 's/^url\((.*)\)$/\1/; s/^[a-z]+="(.*)"$/\1/' | grep -v "^https:"); do      # every file that it points to exists
  [ -e "$out/$l" ] || { echo "docs/site/index.html: $l does not exist"; exit 1; }
done
echo "$out/index.html"
