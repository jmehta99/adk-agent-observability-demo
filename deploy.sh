#!/usr/bin/env bash
# ==============================================================================
# Interactive GCP Cloud Run Deployment Wizard
# AI Agent Observability & FinOps Platform (ADK + BigQuery + Gemini Data Analytics)
# ==============================================================================
# Usage:
#   ./deploy.sh
#
# Notes:
#   - Prompts interactively for GCP project, BigQuery target, login credentials,
#     and optional Gemini Data Analytics settings.
#   - Passwords are read silently and hashed with a random per-deploy SHA-256
#     salt before being passed to Cloud Run (plaintext is never written to Git
#     or Cloud Run environment variables).
#   - Optional: If a local `.env` file exists, its non-placeholder values are
#     loaded as prompt defaults.
# ==============================================================================

set -euo pipefail

# Colors for terminal readability
BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

info()  { echo -e "${BLUE}[INFO]${NC} $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}   $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERR]${NC}  $*" >&2; }

# Verify gcloud CLI is installed
if ! command -v gcloud >/dev/null 2>&1; then
  error "gcloud CLI is not installed. Install from https://cloud.google.com/sdk/docs/install"
  exit 1
fi

# Verify active gcloud authentication
ACTIVE_ACCOUNT=$(gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>/dev/null || true)
if [[ -z "$ACTIVE_ACCOUNT" ]]; then
  error "No active gcloud account found. Run 'gcloud auth login' first."
  exit 1
fi

# Optionally source local .env for default prompt values (never commit .env!)
if [[ -f ".env" ]]; then
  info "Detected local .env file — loading non-secret values as prompt defaults."
  set -a
  # shellcheck disable=SC1091
  source ".env" || true
  set +a
fi

echo ""
echo -e "${BOLD}======================================================================${NC}"
echo -e "${BOLD}  AI Agent Observability & FinOps — Interactive Cloud Run Deployer    ${NC}"
echo -e "${BOLD}======================================================================${NC}"
echo -e "  Active gcloud identity : ${GREEN}${ACTIVE_ACCOUNT}${NC}"
echo ""

# Helper to prompt with default
prompt_default() {
  local prompt_msg="$1"
  local default_val="$2"
  local var_name="$3"
  local input=""
  if [[ -n "$default_val" ]]; then
    read -r -p "${prompt_msg} [${default_val}]: " input
    printf -v "$var_name" '%s' "${input:-$default_val}"
  else
    read -r -p "${prompt_msg}: " input
    printf -v "$var_name" '%s' "$input"
  fi
}

prompt_yes_no() {
  local prompt_msg="$1"
  local default_yn="$2"
  local var_name="$3"
  local input=""
  read -r -p "${prompt_msg} [${default_yn}]: " input
  input="${input:-$default_yn}"
  case "$input" in
    [Yy]*) printf -v "$var_name" '%s' "true" ;;
    *)     printf -v "$var_name" '%s' "false" ;;
  esac
}

# ------------------------------------------------------------------------------
# 1. Google Cloud & Cloud Run Configuration
# ------------------------------------------------------------------------------
echo -e "${BOLD}Step 1/5: Google Cloud & Cloud Run Configuration${NC}"

DETECTED_PROJECT=$(gcloud config get-value project 2>/dev/null || true)
DEFAULT_PROJECT="${GCP_PROJECT:-$DETECTED_PROJECT}"
if [[ "$DEFAULT_PROJECT" == "acme-prod-gcp" || "$DEFAULT_PROJECT" == "(unset)" ]]; then
  DEFAULT_PROJECT="$DETECTED_PROJECT"
fi

while true; do
  prompt_default "  GCP Project ID" "$DEFAULT_PROJECT" PROJECT_ID
  if [[ -n "$PROJECT_ID" ]]; then
    break
  fi
  warn "GCP Project ID cannot be empty."
done

prompt_default "  GCP Region" "${GCP_REGION:-us-central1}" REGION
prompt_default "  Cloud Run Service Name" "${CLOUD_RUN_SERVICE:-agent-observability-dashboard}" SERVICE_NAME
echo ""

# ------------------------------------------------------------------------------
# 2. BigQuery & Gemini Data Analytics Configuration
# ------------------------------------------------------------------------------
echo -e "${BOLD}Step 2/5: BigQuery & Conversational Analytics Configuration${NC}"

prompt_default "  BigQuery Dataset" "${BQ_DATASET:-adk_logs}" DATASET_ID
prompt_default "  BigQuery Table" "${BQ_TABLE:-agent_events}" TABLE_ID
prompt_yes_no  "  Start dashboard in Demo/Synthetic Mode by default? (y/n)" "y" DEMO_DEFAULT
prompt_default "  Published Gemini Data Analytics Agent ID (optional, press Enter for inline BQ mode)" "${CA_DATA_AGENT_ID:-}" CA_AGENT_ID
prompt_default "  Gemini Data Analytics Location" "${CA_LOCATION:-global}" CA_LOC
echo ""

# ------------------------------------------------------------------------------
# 3. Dashboard Authentication Configuration
# ------------------------------------------------------------------------------
echo -e "${BOLD}Step 3/5: Application Login & Security Configuration${NC}"
echo "  Authentication modes:"
echo "    1) password     - Username & Password gate (Recommended)"
echo "    2) email_domain - Allowed corporate email domain(s) gate"
echo "    3) disabled     - No in-app login (ONLY use behind Cloud IAP / private ingress)"

AUTH_CHOICE=""
read -r -p "  Select auth mode [1]: " AUTH_CHOICE
AUTH_CHOICE="${AUTH_CHOICE:-1}"

APP_AUTH_MODE_VAL="password"
APP_USER_VAL=""
APP_SALT_VAL=""
APP_HASH_VAL=""
ALLOWED_DOMAINS_VAL=""
ALLOWED_EMAILS_VAL=""

case "$AUTH_CHOICE" in
  1|password)
    APP_AUTH_MODE_VAL="password"
    DEFAULT_USER="${APP_USERNAME:-admin}"
    if [[ "$DEFAULT_USER" == "REPLACE_WITH_YOUR_USERNAME" ]]; then
      DEFAULT_USER="admin"
    fi
    while true; do
      prompt_default "  Dashboard Login Username" "$DEFAULT_USER" APP_USER_VAL
      if [[ -n "$APP_USER_VAL" ]]; then
        break
      fi
      warn "Username cannot be empty."
    done

    while true; do
      read -r -s -p "  Dashboard Login Password (hidden): " PASS_1
      echo ""
      if [[ ${#PASS_1} -lt 6 ]]; then
        warn "Please choose a password of at least 6 characters."
        continue
      fi
      read -r -s -p "  Confirm Dashboard Login Password (hidden): " PASS_2
      echo ""
      if [[ "$PASS_1" != "$PASS_2" ]]; then
        warn "Passwords do not match. Please try again."
        continue
      fi
      break
    done

    # Generate random 16-byte hex salt and SHA-256 hash so plaintext password is never passed to Cloud Run
    if command -v python3 >/dev/null 2>&1; then
      APP_SALT_VAL=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
      APP_HASH_VAL=$(PASS_INPUT="$PASS_1" SALT_INPUT="$APP_SALT_VAL" python3 -c 'import hashlib, os; print(hashlib.sha256((os.environ["SALT_INPUT"] + ":" + os.environ["PASS_INPUT"]).encode()).hexdigest())')
    elif command -v openssl >/dev/null 2>&1; then
      APP_SALT_VAL=$(openssl rand -hex 16)
      APP_HASH_VAL=$(printf '%s:%s' "$APP_SALT_VAL" "$PASS_1" | openssl dgst -sha256 | awk '{print $NF}')
    else
      error "Either python3 or openssl is required to hash the password securely."
      exit 1
    fi
    unset PASS_1 PASS_2
    ok "Password hashed locally with random salt (plaintext will NOT be stored)."
    ;;
  2|email_domain)
    APP_AUTH_MODE_VAL="email_domain"
    prompt_default "  Allowed Email Domains (comma-separated, e.g., acme.example.com)" "${ALLOWED_EMAIL_DOMAINS:-acme.example.com}" ALLOWED_DOMAINS_VAL
    prompt_default "  Additional Explicitly Allowed Emails (comma-separated, optional)" "${ALLOWED_EMAILS:-}" ALLOWED_EMAILS_VAL
    ;;
  3|disabled)
    APP_AUTH_MODE_VAL="disabled"
    warn "In-app login disabled. Strongly recommend disabling public access below and using Cloud IAP."
    ;;
  *)
    error "Invalid selection: $AUTH_CHOICE"
    exit 1
    ;;
esac

echo ""
prompt_yes_no "  Allow unauthenticated HTTP access to Cloud Run URL? (recommended if using app login) (y/n)" "y" ALLOW_UNAUTH
echo ""

# ------------------------------------------------------------------------------
# 4. GCP APIs, IAM Roles & Optional BigQuery Seeding
# ------------------------------------------------------------------------------
echo -e "${BOLD}Step 4/5: GCP APIs, IAM & Optional BigQuery Initialization${NC}"
prompt_yes_no "  Enable required GCP APIs (Cloud Run, Cloud Build, Artifact Registry, BigQuery, Gemini Data Analytics)? (y/n)" "y" DO_ENABLE_APIS
prompt_yes_no "  Grant BigQuery & Gemini Data Analytics IAM roles to the Cloud Run service account? (y/n)" "y" DO_GRANT_IAM
prompt_yes_no "  Seed BigQuery table (${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}) with synthetic ADK logs? (y/n)" "n" DO_SEED_BQ
echo ""

# ------------------------------------------------------------------------------
# 5. Summary & Confirmation
# ------------------------------------------------------------------------------
echo -e "${BOLD}Step 5/5: Deployment Summary${NC}"
echo "----------------------------------------------------------------------"
echo "  GCP Project ID         : ${PROJECT_ID}"
echo "  Region                 : ${REGION}"
echo "  Cloud Run Service      : ${SERVICE_NAME}"
echo "  BigQuery Target        : ${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}"
echo "  Default Demo Mode      : ${DEMO_DEFAULT}"
echo "  Data Agent ID          : ${CA_AGENT_ID:-<Inline BigQuery Mode>}"
echo "  Auth Mode              : ${APP_AUTH_MODE_VAL}"
if [[ "$APP_AUTH_MODE_VAL" == "password" ]]; then
  echo "  Dashboard Username     : ${APP_USER_VAL}"
  echo "  Dashboard Password     : ******** (salted SHA-256 hash)"
elif [[ "$APP_AUTH_MODE_VAL" == "email_domain" ]]; then
  echo "  Allowed Domains        : ${ALLOWED_DOMAINS_VAL}"
fi
echo "  Public URL Access      : ${ALLOW_UNAUTH}"
echo "  Enable APIs            : ${DO_ENABLE_APIS}"
echo "  Configure IAM Roles    : ${DO_GRANT_IAM}"
echo "  Seed BigQuery Data     : ${DO_SEED_BQ}"
echo "----------------------------------------------------------------------"

prompt_yes_no "Proceed with deployment? (y/n)" "y" CONFIRM_DEPLOY
if [[ "$CONFIRM_DEPLOY" != "true" ]]; then
  warn "Deployment cancelled by user."
  exit 0
fi

# Enable APIs
if [[ "$DO_ENABLE_APIS" == "true" ]]; then
  info "Enabling required GCP APIs on project ${PROJECT_ID}..."
  gcloud services enable \
    run.googleapis.com \
    cloudbuild.googleapis.com \
    artifactregistry.googleapis.com \
    bigquery.googleapis.com \
    geminidataanalytics.googleapis.com \
    --project="${PROJECT_ID}"
  ok "Required APIs enabled."
fi

# Grant IAM Roles to Default Compute Service Account
if [[ "$DO_GRANT_IAM" == "true" ]]; then
  PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")
  RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
  info "Granting BigQuery & Gemini Data Analytics roles to ${RUNTIME_SA}..."
  for ROLE in "roles/bigquery.dataViewer" "roles/bigquery.jobUser" "roles/geminidataanalytics.dataAgentUser"; do
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="serviceAccount:${RUNTIME_SA}" \
      --role="${ROLE}" \
      --quiet >/dev/null
  done
  ok "IAM roles granted to ${RUNTIME_SA}."
fi

# Optional BigQuery Seeding
if [[ "$DO_SEED_BQ" == "true" ]]; then
  info "Seeding BigQuery table ${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}..."
  if python3 -c "import google.cloud.bigquery, pandas, pyarrow" >/dev/null 2>&1; then
    python3 seed_bigquery.py \
      --project "${PROJECT_ID}" \
      --dataset "${DATASET_ID}" \
      --table "${TABLE_ID}"
    ok "BigQuery table seeded."
  else
    warn "Local Python environment is missing BigQuery/pandas packages."
    warn "Run 'pip install -r requirements.txt && python3 seed_bigquery.py --project ${PROJECT_ID} --dataset ${DATASET_ID} --table ${TABLE_ID}' after deploy."
  fi
fi

# Write secure temporary YAML file for Cloud Run env vars (handles commas/special chars safely)
ENV_FILE=$(mktemp /tmp/cloudrun-env-XXXXXX.yaml)
trap 'rm -f "$ENV_FILE"' EXIT
chmod 600 "$ENV_FILE"

cat > "$ENV_FILE" <<EOF
GCP_PROJECT: "${PROJECT_ID}"
BQ_DATASET: "${DATASET_ID}"
BQ_TABLE: "${TABLE_ID}"
DEMO_MODE_DEFAULT: "${DEMO_DEFAULT}"
CA_DATA_AGENT_ID: "${CA_AGENT_ID}"
CA_LOCATION: "${CA_LOC}"
APP_AUTH_MODE: "${APP_AUTH_MODE_VAL}"
APP_USERNAME: "${APP_USER_VAL}"
APP_PASSWORD_SALT: "${APP_SALT_VAL}"
APP_PASSWORD_HASH: "${APP_HASH_VAL}"
ALLOWED_EMAIL_DOMAINS: "${ALLOWED_DOMAINS_VAL}"
ALLOWED_EMAILS: "${ALLOWED_EMAILS_VAL}"
EOF

AUTH_FLAG="--no-allow-unauthenticated"
if [[ "$ALLOW_UNAUTH" == "true" ]]; then
  AUTH_FLAG="--allow-unauthenticated"
fi

info "Building and deploying ${SERVICE_NAME} to Cloud Run (${REGION})..."
gcloud run deploy "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --source=. \
  --platform=managed \
  "${AUTH_FLAG}" \
  --env-vars-file="${ENV_FILE}" \
  --memory=2Gi \
  --cpu=2 \
  --concurrency=160 \
  --timeout=300

SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --platform=managed \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --format="value(status.url)")

echo ""
echo -e "${GREEN}${BOLD}======================================================================${NC}"
echo -e "${GREEN}${BOLD}  Deployment Complete!                                                ${NC}"
echo -e "${GREEN}${BOLD}======================================================================${NC}"
echo -e "  Service URL   : ${BOLD}${SERVICE_URL}${NC}"
echo -e "  BigQuery Ref  : ${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}"
if [[ "$APP_AUTH_MODE_VAL" == "password" ]]; then
  echo -e "  Login User    : ${APP_USER_VAL} (use the password you entered above)"
fi
echo -e "${GREEN}${BOLD}======================================================================${NC}"
echo ""
