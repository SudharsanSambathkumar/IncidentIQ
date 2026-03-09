import streamlit as st
import asyncio
import time

import status
from agent import run_workflow, resume_workflow
from store import store


# ── StatusBox ──────────────────────────────────────────────────────────────────
class StatusBox:
    def __init__(self):
        self.container = st.empty()
        self.lines = [""]

    def add_line(self, initial_message=""):
        self.lines[0] = initial_message
        self._refresh()
        return 0

    def update_line(self, line_idx, new_message):
        self.lines[0] = new_message
        self._refresh()

    def _refresh(self):
        html = f"<div style='font-size:14px; line-height:1.3; color:gray; margin:0;'>{self.lines[0]}</div>"
        self.container.markdown(html, unsafe_allow_html=True)


# ── Session state init ─────────────────────────────────────────────────────────
if "show_popup"       not in st.session_state: st.session_state.show_popup       = False
if "user_choice"      not in st.session_state: st.session_state.user_choice      = None
if "current_query"    not in st.session_state: st.session_state.current_query    = None
if "interrupt_message"not in st.session_state: st.session_state.interrupt_message= ""
if "waiting_for_resume" not in st.session_state: st.session_state.waiting_for_resume = False


# ── Confirmation popup ─────────────────────────────────────────────────────────
@st.dialog("Confirmation Required")
def show_confirmation_popup():
    st.write(st.session_state.interrupt_message)
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("Yes", key="yes_btn", type="primary", use_container_width=True):
            st.session_state.user_choice      = True
            st.session_state.show_popup       = False
            st.session_state.waiting_for_resume = True
            st.rerun()
    with col2:
        if st.button("No", key="no_btn", use_container_width=True):
            st.session_state.user_choice      = False
            st.session_state.show_popup       = False
            st.session_state.waiting_for_resume = True
            st.rerun()

if st.session_state.show_popup:
    show_confirmation_popup()


# ── App title ──────────────────────────────────────────────────────────────────
st.title("Curb")


# ── Sidebar registration ───────────────────────────────────────────────────────
with st.sidebar:
    st.header("User Details")

    if "registered" not in st.session_state:
        st.session_state.registered = False

    if not st.session_state.registered:
        name  = st.text_input("Name")
        email = st.text_input("Email")
        if st.button("Save"):
            if name and email:
                store.put(("user_123", "credentials"), "123", {"name": name, "email": email})
                store.put(("user_123", "memories"),    "123", {"text": f"Name: {name}, Email : {email}"})
                st.session_state.registered  = True
                st.session_state.user_name   = name
                st.session_state.user_email  = email
                st.success(f"Welcome {name}!")
                st.rerun()
            else:
                st.error("Please fill in both fields")
    else:
        st.success(f"Registered as {st.session_state.user_name} ({st.session_state.user_email})")
        if st.button("Logout"):
            st.session_state.registered = False
            st.rerun()


# ── Chat UI ────────────────────────────────────────────────────────────────────
if st.session_state.get("registered", False):

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Resume after HITL
    if st.session_state.waiting_for_resume and st.session_state.user_choice is not None:
        with st.chat_message("assistant"):
            status_box = StatusBox()
            with st.spinner("Processing your response...", show_time=True):
                print(f"Resuming workflow with query: {st.session_state.current_query}")
                print(f"User choice (hitl_response): {st.session_state.user_choice}")

                ai_response = asyncio.run(resume_workflow(
                    st.session_state.current_query,
                    st.session_state.user_choice,
                ))
                print("Final ai_response:", ai_response)

                updates = status.get_status()
                for update in updates:
                    status_box.update_line(0, update)
                    time.sleep(1)
                status_box.update_line(0, "")

                st.markdown(ai_response)
                st.session_state.messages.append({"role": "assistant", "content": ai_response})

        st.session_state.waiting_for_resume = False
        st.session_state.user_choice        = None
        st.session_state.current_query      = None
        st.session_state.interrupt_message  = ""
        st.rerun()

    # Chat input
    if prompt := st.chat_input("Type your message here..."):
        status.clear_status()

        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            status_box = StatusBox()
            with st.spinner("Creating Response", show_time=True):
                print(f"Running workflow with prompt: {prompt}")
                ai_response = asyncio.run(run_workflow(prompt))
                print("Initial ai_response:", ai_response)

                if "__interrupt__" in ai_response:
                    print("Interrupt detected - showing popup")
                    interrupt_payload = ai_response["__interrupt__"][0].value
                    interrupt_prompt  = interrupt_payload.get("prompt", "Do you want to proceed?")

                    st.session_state.current_query     = prompt
                    st.session_state.interrupt_message = interrupt_prompt
                    st.session_state.show_popup        = True
                    st.session_state.user_choice       = None

                    st.write("⚠️ **Action requires confirmation:**")
                    st.write(interrupt_prompt)
                    st.info("Please respond using the confirmation dialog.")
                    st.rerun()
                else:
                    print("Normal response - no interrupt")
                    updates = status.get_status()
                    for update in updates:
                        status_box.update_line(0, update)
                        time.sleep(1)
                    status_box.update_line(0, "")

                    st.markdown(ai_response)
                    st.session_state.messages.append({"role": "assistant", "content": ai_response})
