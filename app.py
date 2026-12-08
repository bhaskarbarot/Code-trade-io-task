from datetime import date

import streamlit as st

from agent import run_question

st.set_page_config(page_title="Meridian Policy Assistant")
st.title("Meridian Policy Assistant")

with st.sidebar:
    role = st.selectbox("Role", ["employee", "manager", "hr"])   # I modify it as needed of  my roles 
    as_of = st.date_input("Question date (as of)", value=date.today())
    region = st.selectbox("Region", ["", "INDIA", "EU"])
    user_id = st.text_input("User id (for balance / claims)", value="user-in-001")

question = st.text_area("Your question", placeholder="How many annual leave days do India employees get?")


def ask(confirm=False):
    with st.spinner("Checking the policies..."):
        st.session_state.result = run_question(question, role=role, as_of_date=as_of.isoformat(),
                                               user_id=user_id or None, region=region or None, confirm=confirm)


if st.button("Ask", type="primary") and question.strip():
    ask()

result = st.session_state.get("result")
if result:
    if result["abstained"]:
        st.warning(result["answer"])
    else:
        st.success(result["answer"])
    if result.get("conflict_note"):
        st.info("Conflict: " + result["conflict_note"])

    action = result.get("action") or {}
    if action.get("status") == "needs_confirmation":
        if st.button("Confirm and submit claim"):
            ask(confirm=True)
            st.rerun()

    st.subheader("Sources")
    if not result["citations"]:
        st.write("No sources cited.")
    for c in result["citations"]:
        if c.get("source") == "mock_api":
            st.markdown(f"- **Live API data**: `{c['endpoint']}`")
        else:
            st.markdown(f"- **{c['doc_id']}**, {c['version']}, {c['location']}")
    st.caption(f"Language: {result['language']} · {result['latency_ms']} ms · "
               f"tokens in/out: {result['tokens_in']}/{result['tokens_out']} · as of {result['as_of_date']}")