#!/usr/bin/env bash
# Usage:  bash scripts/deploy_github.sh <github-username> [repo-name]
# Needs: git, and EITHER GitHub CLI (`gh auth login` done) OR an empty repo you created on github.com
set -e
USER_NAME="${1:?GitHub username required}"
REPO="${2:-company-analytics-portfolio}"
git init -b main 2>/dev/null || true
git add .
git commit -m "Company analytics portfolio: churn, CLV vs CAC, discount leakage, cross-sell" || true
if command -v gh >/dev/null 2>&1; then
  gh repo create "$USER_NAME/$REPO" --public --source=. --remote=origin --push
else
  git remote add origin "https://github.com/$USER_NAME/$REPO.git" 2>/dev/null || true
  git push -u origin main
fi
echo "Pushed: https://github.com/$USER_NAME/$REPO  (GitHub Actions will rebuild everything on every push)"
