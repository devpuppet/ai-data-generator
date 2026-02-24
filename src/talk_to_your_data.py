import streamlit as st

from service.generate_options import GenerateOptions
from src.container import container

import pandas as pd

ai_service = container.ai_service()
database_service = container.database_service()

if "messages" not in st.session_state:
    st.session_state.messages = []

chat_container = st.container(border=True)

with chat_container:
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.markdown(message["content"])
            else:
                st.code(message["sql"], language="sql")
                st.table(pd.DataFrame(message["rows"]))

    if prompt := st.chat_input("Ask a question"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            select_query = ai_service.generate_response(
                f"Return only the SQL statement for the following request: {prompt}", GenerateOptions())

            if not select_query.text:
                st.warning(f"An error occurred:\n {select_query.error}")
            else:
                st.code(select_query.text, language="sql")
                rows = database_service.select(select_query.text)
                st.table(pd.DataFrame(rows))

        st.session_state.messages.append({"role": "assistant", "sql": select_query.text, "rows": rows})
