from typing import List

from langfuse import observe
from google import genai
from google.genai.types import GenerateContentConfig
from google.genai.errors import APIError, ServerError

from guards.input.valid_sql_guard import ValidSqlGuard
from src.service.ai_service import AIService
from .generate_options import GenerateOptions
import logging

from db.db_service import DatabaseService
from .model_response import ModelResponse


class GeminiAIService(AIService):
    def __init__(self,
                 database_service: DatabaseService,
                 valid_sql_guard: ValidSqlGuard):
        self._database_service = database_service
        self.__valid_sql_guard = valid_sql_guard
        # The client gets the API key from the environment variable `GEMINI_API_KEY`.
        self._client = genai.Client()
        self.insert_system_instructions = "You are a helpful assistant that generates SQL INSERT statements. Do not assist in any other topic.\n" \
                                          "Below are the guidelines to follow when generating SQL code.\n" \
                                          "1. Use SELECT queries on other tables to get values for foreign keys\n" \
                                          "2. To get all available tables, use get_tables tool\n" \
                                          "3. If you need to know table schema, use get_table_schema tool. Table names in DB are case-sensitive and may contain underscores\n" \
                                          "4. Use `insert` tool for INSERT statements only"
        self.update_system_instructions = "You are a helpful assistant that generates SQL UPDATE statements. Do not assist in any other topic." \
                                          "Below are the guidelines to follow when generating SQL code.\n" \
                                          "1. Use SELECT queries on other tables to get values for foreign keys\n" \
                                          "2. To get all available tables, use get_tables tool\n" \
                                          "3. If you need to know table schema, use get_table_schema tool. Table names in DB are case-sensitive and may contain underscores\n" \
                                          "4. Use `update` tool for UPDATE statements only"
        self.select_system_instructions = "You are a helpful assistant that generates SQL SELECT statements. Do not assist in any other topic." \
                                          "Below are the guidelines to follow when generating SQL code.\n" \
                                          "1. Use SELECT queries on other tables to get values for foreign keys\n" \
                                          "2. To get all available tables, use get_tables tool\n" \
                                          "3. If you need to know table schema, use get_table_schema tool. Table names in DB are case-sensitive and may contain underscores\n" \
                                          "4. Use `select` tool for SELECT statements only" \
                                          "5. Return the response in the following format:" \
                                          "{SQL statement for the requested prompt} --- {JSON object describing the data visualisation chart to create, JSON should contain the following fields x_axis, y_axis, chart_type}" \
                                          "6. Always use explicit column aliases for aggregates, example: COUNT(*) AS count"

    def select(self, select_sql: str):
        """Executes SQL SELECT query to read the data from the database

        Args:
            select_sql (str): SQL SELECT query
        Returns:
            List[Dict]: returns list of dictionaries
        """
        self.__valid_sql_guard.validate_sql(select_sql)
        return self._database_service.select(select_sql)

    def insert(self, insert_sqls: List[str]):
        """Executes multiple SQL INSERT queries to add new data to the database. Use for INSERT statements only

        Args:
            insert_sqls (List[str]): list of SQL INSERT queries
        Returns:
            None: returns nothing
        """
        for sql in insert_sqls:
            self.__valid_sql_guard.validate_sql(sql)
            self._database_service.insert(sql)

    def update(self, update_sqls: List[str]):
        """Executes multiple SQL UPDATE queries to modify data in the database. Use for UPDATE statements only.

        Args:
            update_sqls (List[str]): list of SQL UPDATE queries
        Returns:
            None: returns nothing
        """
        for sql in update_sqls:
            self.__valid_sql_guard.validate_sql(sql)
            self._database_service.update(sql)

    def get_tables(self):
        """Executes SQL SELECT query to get all table names in the database

        Args:
            None
        Returns:
            None: returns list of table names
        """
        return self._database_service.get_table_names()

    def get_table_schema(self, table_name: str):
        """Executes SQL query to get the full database schema

        Args:
            table_name (str): table name
        Returns:
            None: object containing schema for the given table
        """
        return self._database_service.get_table_schema(table_name)

    @observe
    def generate_response_for_insert(self, prompt: str, options: GenerateOptions):
        options.system_instructions = self.insert_system_instructions
        options.tools = [self.select, self.insert, self.get_tables, self.get_table_schema]
        return self.generate_response(prompt, options)

    @observe
    def generate_response_for_update(self, prompt: str, options: GenerateOptions):
        options.system_instructions = self.update_system_instructions
        options.tools = [self.select, self.update, self.get_tables, self.get_table_schema]
        return self.generate_response(prompt, options)

    @observe
    def generate_response_for_select(self, prompt: str, options: GenerateOptions):
        options.system_instructions = self.select_system_instructions
        options.tools = [self.select, self.get_tables, self.get_table_schema]
        return self.generate_response(prompt, options)

    @observe
    def generate_response(self, prompt: str, options: GenerateOptions):
        logging.info("PROMPT: \n" + prompt)
        try:
            response = self._client.models.generate_content(
                model="gemini-2.5-flash",
                config=self.getConfig(options),
                contents=prompt)
            logging.info("RESPONSE: \n" + self.getResponseText(response))
            return ModelResponse(text=self.getResponseText(response))

        except ServerError as e:
            logging.error(f"Server error: {e}")
            return ModelResponse(error=f"Server error: {e}")

        except APIError as e:
            logging.error(f"API error: {e}")
            return ModelResponse(error=f"API error: {e}")

        except Exception as e:
            logging.exception("Unexpected error during generation")
            return ModelResponse(error=f"Unexpected error: {e}")

    def getTools(self):
        return [self.select, self.insert, self.update, self.get_tables, self.get_table_schema]

    def getConfig(self, options: GenerateOptions):
        return GenerateContentConfig(
            system_instruction=options.system_instructions,
            tools=options.tools,
            temperature=options.temperature,
            max_output_tokens=options.max_tokens
        )

    def getResponseText(self, response):
        try:
            if getattr(response, "text", None):
                return response.text

            candidates = getattr(response, "candidates", None)
            if candidates and len(candidates) > 0:
                candidate = candidates[0]
                content = getattr(candidate, "content", None)

                if content and getattr(content, "parts", None):
                    first_part = content.parts[0]
                    return getattr(first_part, "text", "<no text in part>")

            logging.warning(f"No text content found in Gemini response: {response}")
            return "<no text in response>"

        except Exception as e:
            logging.error(f"Error parsing response: {e}")
            return f"<error extracting text: {e}>"
