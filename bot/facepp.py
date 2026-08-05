name=bot/facepp.py
import os
import aiohttp
from dotenv import load_dotenv
load_dotenv()

FACEPP_KEY = os.getenv("FACEPP_API_KEY")
FACEPP_SECRET = os.getenv("FACEPP_API_SECRET")
FACESET_TOKEN = os.getenv("FACEPP_FACESET_TOKEN", "attendance_faceset")
BASE = "https://api-us.faceplusplus.com/facepp/v3"

async def detect_and_add_face_async(image_path: str):
    """
    Detect face in image and add to faceset. Returns face_token or raises.
    """
    async with aiohttp.ClientSession() as sess:
        # detect
        detect_url = f"{BASE}/detect"
        data = {"api_key": FACEPP_KEY, "api_secret": FACEPP_SECRET}
        with open(image_path, "rb") as f:
            files = {"image_file": f}
            # aiohttp supports multipart via data param
            form = aiohttp.FormData()
            form.add_field("api_key", FACEPP_KEY)
            form.add_field("api_secret", FACEPP_SECRET)
            form.add_field("image_file", f, filename="image.jpg", content_type="image/jpeg")
            async with sess.post(detect_url, data=form) as r:
                jd = await r.json()
        faces = jd.get("faces", [])
        if not faces:
            raise RuntimeError("Face++ detect: no face found")
        face_token = faces[0]["face_token"]
        # add to faceset
        add_url = f"{BASE}/faceset/addface"
        form2 = aiohttp.FormData()
        form2.add_field("api_key", FACEPP_KEY)
        form2.add_field("api_secret", FACEPP_SECRET)
        form2.add_field("faceset_token", FACESET_TOKEN)
        form2.add_field("face_tokens", face_token)
        async with aiohttp.ClientSession() as sess2:
            async with sess2.post(add_url, data=form2) as r2:
                jd2 = await r2.json()
        return face_token

async def search_face_async(image_path: str):
    """
    Search face in faceset. Returns the API JSON.
    """
    async with aiohttp.ClientSession() as sess:
        search_url = f"{BASE}/search"
        with open(image_path, "rb") as f:
            form = aiohttp.FormData()
            form.add_field("api_key", FACEPP_KEY)
            form.add_field("api_secret", FACEPP_SECRET)
            form.add_field("faceset_token", FACESET_TOKEN)
            form.add_field("image_file", f, filename="image.jpg", content_type="image/jpeg")
            async with sess.post(search_url, data=form) as r:
                jd = await r.json()
        return jd