import hashlib
import hmac
import os
import streamlit as st

PLACEHOLDER_VALUES = {
    "",
    "REPLACE_WITH_YOUR_USERNAME",
    "REPLACE_WITH_YOUR_PASSWORD",
    "CHANGE_ME",
    "YOUR_PASSWORD_HERE",
}


def _get_auth_mode() -> str:
    return os.environ.get("APP_AUTH_MODE", "password").strip().lower()


def _parse_csv_env(var_name: str) -> list[str]:
    raw = os.environ.get(var_name, "")
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


def _compute_password_hash(password: str, salt: str) -> str:
    payload = f"{salt}:{password}" if salt else password
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _verify_password_credentials(username: str, password: str) -> tuple[bool, str]:
    """Validates username and password against environment variables (constant-time)."""
    expected_user = os.environ.get("APP_USERNAME", "").strip()
    expected_hash = os.environ.get("APP_PASSWORD_HASH", "").strip().lower()
    password_salt = os.environ.get("APP_PASSWORD_SALT", "").strip()
    expected_plain = os.environ.get("APP_PASSWORD", "")

    if expected_user in PLACEHOLDER_VALUES:
        return False, "Authentication is not configured (`APP_USERNAME` is missing or still a placeholder)."

    has_hash = bool(expected_hash)
    has_plain = expected_plain not in PLACEHOLDER_VALUES

    if not has_hash and not has_plain:
        return False, (
            "Authentication is not configured (`APP_PASSWORD_HASH` or `APP_PASSWORD` must be set). "
            "Run `./deploy.sh` or configure your local `.env` file."
        )

    user_ok = hmac.compare_digest(username.strip(), expected_user)

    if has_hash:
        candidate_hash = _compute_password_hash(password, password_salt)
        pass_ok = hmac.compare_digest(candidate_hash, expected_hash)
    else:
        pass_ok = hmac.compare_digest(password, expected_plain)

    if user_ok and pass_ok:
        return True, ""
    return False, "Invalid username or password. Please check your credentials and try again."


def _is_valid_email(email: str) -> tuple[bool, str]:
    """Validates email against ALLOWED_EMAIL_DOMAINS / ALLOWED_EMAILS env vars."""
    allowed_domains = _parse_csv_env("ALLOWED_EMAIL_DOMAINS")
    allowed_emails = _parse_csv_env("ALLOWED_EMAILS")

    if not allowed_domains and not allowed_emails:
        return False, (
            "Email domain authentication is not configured. Set `ALLOWED_EMAIL_DOMAINS` "
            "or `ALLOWED_EMAILS` environment variables."
        )

    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        return False, "Please enter a valid email address."

    if clean_email in allowed_emails:
        return True, ""

    domain = clean_email.split("@")[-1]
    if domain in allowed_domains:
        return True, ""

    domains_display = ", ".join(f"@{d}" for d in allowed_domains) if allowed_domains else "authorized accounts"
    return False, f"Access Denied: Please sign in with an authorized account ({domains_display})."


def init_session_state():
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False
    if "user_identity" not in st.session_state:
        st.session_state["user_identity"] = ""


def render_login_page():
    """Renders an environment-configured login gate matching the dark cyber theme."""
    auth_mode = _get_auth_mode()

    st.markdown(
        """
        <style>
        .security-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: rgba(66, 133, 244, 0.12);
            color: #8AB4F8;
            border: 1px solid rgba(66, 133, 244, 0.30);
            padding: 5px 14px;
            border-radius: 20px;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.03em;
            margin-bottom: 18px;
        }
        .login-title {
            font-family: 'Outfit', sans-serif;
            font-size: 24px;
            font-weight: 700;
            color: #E8EAED;
            margin-bottom: 6px;
        }
        .login-subtitle {
            font-size: 13px;
            color: #9AA0A6;
            margin-bottom: 24px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    _, col2, _ = st.columns([1, 1.8, 1])
    with col2:
        if auth_mode == "email_domain":
            badge_label = "🔒 Corporate Domain Protected"
            subtitle = "Sign in with your authorized corporate email identity"
        else:
            badge_label = "🔒 Protected Observability Console"
            subtitle = "Sign in with the credentials configured during deployment"

        st.markdown(
            f"""
            <div style="text-align: center; margin-top: 48px;">
                <div class="security-badge">{badge_label}</div>
                <div class="login-title">AI Agent Observability & FinOps</div>
                <div class="login-subtitle">{subtitle}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if auth_mode == "email_domain":
            allowed_domains = _parse_csv_env("ALLOWED_EMAIL_DOMAINS")
            placeholder = f"user@{allowed_domains[0]}" if allowed_domains else "user@acme.example.com"
            with st.form("email_login_form", clear_on_submit=False):
                email = st.text_input("Corporate Email", placeholder=placeholder, key="input_email")
                submit = st.form_submit_button("Sign In", use_container_width=True, type="primary")
                if submit:
                    ok, err_msg = _is_valid_email(email)
                    if ok:
                        st.session_state["authenticated"] = True
                        st.session_state["user_identity"] = email.strip().lower()
                        st.success(f"Authenticated as {email.strip().lower()}. Redirecting...")
                        st.rerun()
                    else:
                        st.error(err_msg)
        else:
            # Default: Username + Password authentication
            with st.form("password_login_form", clear_on_submit=False):
                username = st.text_input("Username", placeholder="Enter your username", key="input_username")
                password = st.text_input("Password", type="password", placeholder="Enter your password", key="input_password")
                submit = st.form_submit_button("Sign In", use_container_width=True, type="primary")

                if submit:
                    ok, err_msg = _verify_password_credentials(username, password)
                    if ok:
                        st.session_state["authenticated"] = True
                        st.session_state["user_identity"] = username.strip()
                        st.success(f"Signed in as {username.strip()}. Loading dashboard...")
                        st.rerun()
                    else:
                        st.error(err_msg)

        st.caption(
            "💡 Credentials are configured via environment variables (`APP_USERNAME` / `APP_PASSWORD_HASH`) "
            "or Google Cloud Secret Manager during `./deploy.sh`. Never commit secrets to source control."
        )


def check_authentication() -> bool:
    """Enforces authentication. Returns True if authenticated, otherwise shows login and stops."""
    init_session_state()

    if _get_auth_mode() == "disabled":
        st.session_state["authenticated"] = True
        st.session_state["user_identity"] = "IAP / Unauthenticated Mode"
        return True

    if not st.session_state["authenticated"]:
        render_login_page()
        return False
    return True


def render_user_profile():
    """Renders active user identity and sign-out control in the sidebar."""
    if st.session_state.get("authenticated", False):
        user_identity = st.session_state.get("user_identity", "Authenticated User")
        st.sidebar.markdown(
            f"""
            <div style="padding: 10px 12px; background: rgba(66, 133, 244, 0.08); border: 1px solid rgba(66, 133, 244, 0.2); border-radius: 8px; margin-bottom: 15px;">
                <div style="font-size: 11px; color: #9AA0A6; font-weight: 500;">SIGNED IN AS</div>
                <div style="font-size: 12px; color: #4285F4; font-weight: 600; text-overflow: ellipsis; overflow: hidden;">{user_identity}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if _get_auth_mode() != "disabled":
            if st.sidebar.button("🔒 Sign Out", use_container_width=True, key="btn_signout"):
                st.session_state["authenticated"] = False
                st.session_state["user_identity"] = ""
                st.rerun()
