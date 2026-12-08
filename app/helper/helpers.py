from app.db.db_connection import db_connection
from dotenv import load_dotenv
import os
import jwt
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, WebSocket
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings

load_dotenv()

def check_author(author_id):
    con = db_connection()
    cur = con.cursor()

    cur.execute(
        """
            SELECT name FROM authors WHERE author_id = %s;
        """, (author_id,)
    )

    res = cur.fetchone()
    cur.close()
    con.close()
    return res[0]

def check_admin(admin_id):
    con = db_connection()
    cur = con.cursor()

    cur.execute(
        """
            SELECT name FROM admins WHERE admin_id = %s;
        """, (admin_id,)
    )

    res = cur.fetchone()
    cur.close()
    con.close()
    return res[0]


# generate jwt after successful login
def generate_token(user_id,role):

    expiry_date = datetime.now(timezone.utc) + timedelta(minutes=60)
    token = jwt.encode({"id":user_id, "role":role, "exp":expiry_date}, os.getenv('SECRET_KEY'), 'HS256')

    return token

def get_current_user(request: Request= None, websocket: WebSocket = None):
    token = None
    cookies = {}

    if request:
        cookies = request.cookies
    elif websocket:
        cookies = websocket.cookies

    if 'access_token_admin' in cookies:
        token = cookies['access_token_admin']
    elif 'access_token_author' in cookies:
        token = cookies['access_token_author']

    if not token:
        raise HTTPException(
            status_code=401,
            detail={
                "success": False,
                "code": 401,
                "data": {},
                "message": "Authentication failed",
                "error": "Not authenticated"
            }
        )
    try:
        payload = jwt.decode(
            token,
            os.getenv("SECRET_KEY"),
            algorithms=["HS256"]
        )
        return payload

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail={
                "success": False,
                "code": 401,
                "message": "Authentication failed",
                "data": {},
                "error": "Token expired"
            }
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail={
                "success": False,
                "code": 401,
                "message": "Authentication failed",
                "data": {},
                "error": "Invalid token"
            }
        )
    

def require_author(current_user = Depends(get_current_user)):
    
    if current_user['role'] != 'author':
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "code": 403,
                "message": "Autherization failed",
                "data": {},
                "error": "Unauthorized Access"
            }
        )
    
    if current_user['id'] != "" and current_user['id'] is not None:
        res = check_author(current_user['id'])
        if not res:
            raise HTTPException(
                status_code=401,
                detail={
                    "success": False,
                    "code": 401,
                    "message": "Authentication failed",
                    "data": {},
                    "error": f"This user_id {current_user['id']} is no longer exists"
                }
            )
        current_user['name'] = res
    
    return current_user

def require_admin(current_user = Depends(get_current_user)):
    
    if current_user['role'] != 'admin':
        raise HTTPException(
            status_code=403,
            detail={
                "success": False,
                "code": 403,
                "message": "Autherization failed",
                "data": {},
                "error": "Unauthorized Access"
            }
        )
    
    if current_user['id'] != "" and current_user['id'] is not None:
        res = check_admin(current_user['id'])
        if not res:
            raise HTTPException(
                status_code=401,
                detail={
                    "success": False,
                    "code": 401,
                    "message": "Authentication failed",
                    "data": {},
                    "error": f"This user_id {current_user['id']} is no longer exists"
                }
            )
        current_user['name'] = res
    
    return current_user


# save files in zure blob
def save_file_blob_storage(file, file_path, file_name):

    blob_name = f"{file_path}/{file_name}"

    try:
        acc_url = os.getenv('AZURE_ACC_URL')
        container_name = os.getenv('AZURE_STORAGE_CONTAINER_NAME', 'uploads')
        
        # serv_client = BlobServiceClient(account_url=acc_url, credential=DefaultAzureCredential())

        # ----- localhost ----
        serv_client = BlobServiceClient.from_connection_string(os.getenv('CONNECTION_STRING_STORAGE'))

        blob_client = serv_client.get_blob_client(container=container_name, blob=blob_name)

        content_type = ContentSettings(
            content_type=file.content_type,
            content_disposition="inline"
        )

        blob_client.upload_blob(file.file, overwrite=True, content_settings=content_type) #overwrite=True prevents errors if a file with the same name is uploaded

        print("Image Uploaded successfully")
        print(blob_client)

        return {
            "file_path": blob_name,
            "status": True
        }
    except Exception as e:
        print("Azure Blob Storage Error: ", e)
        raise HTTPException(
            status_code=500,
            detail={
                "success": False,
                "code": 500,
                "message": "Not able to upload file",
                "data": {},
                "error": "Failed to upload the file to storage"
            }
        )



def image_sas_url_generate(blob_name: str):
    if not blob_name:
        return None

    try:
        acc_url = os.getenv('AZURE_ACC_URL')
        container_name = os.getenv('AZURE_STORAGE_CONTAINER_NAME', 'uploads')

        # service_client = BlobServiceClient(account_url=acc_url, credential=DefaultAzureCredential())

        # ----localhost----
        service_client = BlobServiceClient.from_connection_string(os.getenv('CONNECTION_STRING_STORAGE'))


        start_time = datetime.now(timezone.utc) - timedelta(minutes=2)
        end_time = datetime.now(timezone.utc) + timedelta(minutes=30)

        # it is kind of master key for 30min asked from azure access dir
        # user_delegation_key = service_client.get_user_delegation_key(key_start_time=start_time, key_expiry_time=end_time)

        # and this will create actual url from master key
        sas_token = generate_blob_sas(
            account_name=service_client.account_name,
            account_key=service_client.credential.account_key, # ---localhost
            container_name=container_name,
            blob_name=blob_name,
            # user_delegation_key=user_delegation_key,
            permission=BlobSasPermissions(read=True),
            expiry=end_time
        )

        return f"{acc_url}/{container_name}/{blob_name}?{sas_token}"

    except Exception as e:
        print("Error generating SAS URL: ", e)
        return None