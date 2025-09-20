import json
import pandas as pd
import streamlit as st
import logging
from datetime import datetime
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_openai.embeddings import OpenAIEmbeddings
from langchain_community.document_loaders import PyPDFium2Loader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from openai import OpenAI
from tools.retrieval import RetrievalTool
from tools.cs import CSAgentTool
from tools.sni_checking import CekSNI, AnalisisSNI, AnalisisCompliance

from prompt.system import get_system_prompt

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(f'sni_{datetime.now().strftime("%Y%m%d")}.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger('sniAssistant')
load_dotenv()

def get_current_user():
    with open('data/user_data.json', 'r') as f:
        users = json.load(f)
        return users[0] if users else {
            "nama": "Current User",
            "saldo": 1000000,
            "city": "Bandung",
            "pekerjaan": "Employee",
            "umur": 30,
            "gender": "Male"
        }

def show_user_info():
    if 'user' not in st.session_state:
        st.session_state.user = get_current_user()
        
    if st.session_state.user:
        with st.expander("User Info"):
            st.write(f"Hi, {st.session_state.user['nama']}")
            st.write(f"Saldo: Rp {st.session_state.user['saldo']:,}")
            st.write(f"Kota: {st.session_state.user['city']}")
            st.write(f"Pekerjaan: {st.session_state.user['pekerjaan']}")
            st.write(f"Umur: {st.session_state.user['umur']}")
            st.write(f"Gender: {st.session_state.user['gender']}")
            
@st.cache_resource
def load_and_process_pdf():
    logger.info("Starting PDF loading and processing")
    try:
        loader = PyPDFium2Loader('FAQ_BJB.pdf')
        documents = loader.load()
        logger.info(f"Successfully loaded PDF with {len(documents)} pages")

        full_text = ""
        for page in documents:
            full_text += page.page_content + "\n\n"
        
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=3047, chunk_overlap=400)
        docs = text_splitter.split_text(full_text)
        logger.info(f"Split text into {len(docs)} chunks")
        
        embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
        vector_store = Chroma.from_texts(
            docs,
            embedding=embeddings,
            collection_name="hci_1",
            persist_directory="chroma_db"
        )
        logger.info("Successfully created vector store")
        return vector_store
    except Exception as e:
        logger.error(f"Error in load_and_process_pdf: {str(e)}", exc_info=True)
        raise

def run_conversation(user_prompt: str, system_prompt: str, conversation_history):
    logger.info("Starting new conversation")
    logger.debug(f"User prompt: {user_prompt}")
    
    try:
        client = OpenAI()
        MODEL = 'gpt-4o'
        logger.info(f"Using model: {MODEL}")
        
        messages = [
            {"role": "system", "content": system_prompt},
        ] + conversation_history + [
            {"role": "user", "content": user_prompt},
        ]

        tools = [
            RetrievalTool(),
            CSAgentTool(),
            # SNI Tools
            CekSNI(),
            AnalisisSNI(),
            AnalisisCompliance(),
        ]
        
        tools_scheme = [{
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.args_schema.schema()
            }
        } for tool in tools]
        
        logger.info(f"Initialized {len(tools)} tools")

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools_scheme,
            max_tokens=4096
        )
        
        response_message = response.choices[0].message
        tool_calls = response_message.tool_calls

        if not tool_calls:
            return {
                "response": response_message.content,
                "tools": None,
                "cs_agent": False
            }

        final_response = None
        final_tools_response = None
        cs_agent = False

        while tool_calls:
            available_functions = {
                "retrieval_tool": RetrievalTool().run,
                "cs_tool": CSAgentTool().run,
                # SNI Functions
                "cek_sni": CekSNI().run,
                "analisis_sni": AnalisisSNI().run,
                "analisis_compliance": AnalisisCompliance().run,
            }
            
            messages.append(response_message)

            for tool_call in tool_calls:
                function_name = tool_call.function.name
                function_to_call = available_functions[function_name]
                function_args = json.loads(tool_call.function.arguments)
                
                function_response = function_to_call(**function_args)
                
                messages.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": json.dumps(function_response),
                })
                
                final_tools_response = function_response
                if isinstance(final_tools_response, dict) and final_tools_response.get("tools"):
                    cs_agent = True

            next_response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=tools_scheme
            )
            
            response_message = next_response.choices[0].message
            tool_calls = response_message.tool_calls
            
            if not tool_calls:
                final_response = response_message.content
                break

        return {
            "response": final_response,
            "tools": final_tools_response,
            "cs_agent": cs_agent
        }
    
    except Exception as e:
        logger.error(f"Error in run_conversation: {str(e)}", exc_info=True)
        return {
            "response": "Maaf, terjadi kesalahan internal. Silakan coba lagi nanti.",
            "tools": None,
            "cs_agent": False
        }

def main():
    st.title("SNI Chatbot Assistant")
    show_user_info()
    
    try:
        vector_store = load_and_process_pdf()
    except Exception as e:
        logger.error(f"Failed to load vector store: {str(e)}")
        st.error("Failed to initialize application. Please check the logs.")
        return

    if 'conversation_history' not in st.session_state:
        st.session_state.conversation_history = []

    system_prompt = get_system_prompt()

    for message in st.session_state.conversation_history:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    user_input = st.chat_input("Masukkan pesan Anda:")

    if user_input:
        with st.chat_message("user"):
            st.write(user_input)

        st.session_state.conversation_history.append({
            "role": "user",
            "content": user_input
        })
        
        try:
            response = run_conversation(
                user_input,
                system_prompt,
                st.session_state.conversation_history
            )
            
            if response['response'] == "Maaf, terjadi kesalahan internal. Silakan coba lagi nanti.":
                st.error(response['response'])
            else:
                with st.chat_message("assistant"):
                    st.write(response['response'])
                st.session_state.conversation_history.append({
                    "role": "assistant",
                    "content": response['response']
                })
        
        except Exception as e:
            logger.error(f"Error processing user input: {str(e)}", exc_info=True)
            st.error("Terjadi kesalahan saat memproses permintaan Anda. Silakan coba lagi nanti.")

if __name__ == "__main__":
    main()