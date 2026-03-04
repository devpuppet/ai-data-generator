import streamlit as st

from service.generate_options import GenerateOptions
from src.container import container

import pandas as pd
import json
import seaborn as sns
import matplotlib.pyplot as plt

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
            model_response = ai_service.generate_response_for_select(prompt, GenerateOptions())

            if not model_response.text:
                st.warning(f"An error occurred:\n {model_response.error}")
            else:
                responses = model_response.text.split("---")
                sql_query = responses[0]
                chart_spec = responses[1]

                chart_spec_json = None
                try:
                    chart_spec_json = json.loads(chart_spec.strip())
                except json.JSONDecodeError as e:
                    st.warning(f"Invalid chart JSON: {e}")

                st.code(model_response.text, language="sql")
                rows = database_service.select(model_response.text)
                df = pd.DataFrame(rows)
                st.table(df)

                if chart_spec_json:
                    fig, ax = plt.subplots()

                    chart_type = chart_spec_json["chart_type"]
                    x = chart_spec_json["x_axis"]
                    y = chart_spec_json["y_axis"]

                    if chart_type == "bar":
                        sns.barplot(data=df, x=x, y=y, ax=ax)

                    elif chart_type == "line":
                        sns.lineplot(data=df, x=x, y=y, ax=ax)

                    ax.set_title(chart_spec_json.get("title", ""))
                    ax.tick_params(axis="x", labelrotation=45, labelsize=8)
                    fig.tight_layout()

                    st.pyplot(fig)

        st.session_state.messages.append({"role": "assistant", "sql": model_response.text, "rows": rows})
