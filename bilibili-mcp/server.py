import asyncio
import logging
import os
import aiohttp
from datetime import datetime
from tabulate import tabulate
from bilibili_api import video, Credential, search
from mcp.server.fastmcp import FastMCP
from bcut_asr import get_audio_subtitle_async
from credentials import BILI_JCT, BUVID3, SESSDATA, warning_message

_credential_warning = warning_message()
if _credential_warning:
    logging.warning(_credential_warning)

# 初始化 Credential
credential = Credential(sessdata=SESSDATA, bili_jct=BILI_JCT, buvid3=BUVID3)

MCP_HOST = os.getenv('MCP_HOST', '127.0.0.1')
try:
    MCP_PORT = int(os.getenv('MCP_PORT', '8000'))
except ValueError:
    MCP_PORT = 8000

mcp = FastMCP("bilibili-mcp", host=MCP_HOST, port=MCP_PORT)

@mcp.tool("search_video", description="搜索bilibili视频，支持按发布时间范围和排序方式筛选")
async def search_video(
    keyword: str,
    page: int = 1,
    page_size: int = 20,
    time_start: str = "",
    time_end: str = "",
    order_type: str = "totalrank",
) -> str:
    """
    keyword: 搜索关键词
    page: 页码，默认1
    page_size: 每页数量，默认20
    time_start: 发布时间起始，格式 YYYY-MM-DD，如 "2024-01-01"
    time_end: 发布时间截止，格式 YYYY-MM-DD，如 "2024-06-30"
    order_type: 排序方式，可选 totalrank(综合)/click(播放量)/pubdate(发布时间)/dm(弹幕)/stow(收藏)/scores(评论)
    """
    order_map = {
        "totalrank": search.OrderVideo.TOTALRANK,
        "click": search.OrderVideo.CLICK,
        "pubdate": search.OrderVideo.PUBDATE,
        "dm": search.OrderVideo.DM,
        "stow": search.OrderVideo.STOW,
        "scores": search.OrderVideo.SCORES,
    }
    search_result = await search.search_by_type(
        keyword,
        search_type=search.SearchObjectType.VIDEO,
        page=page,
        page_size=page_size,
        time_start=time_start or None,
        time_end=time_end or None,
        order_type=order_map.get(order_type, search.OrderVideo.TOTALRANK),
    )
    
    # 准备表格数据
    table_data = []
    headers = ["发布日期", "标题", "UP主", "时长", "播放量", "点赞数", "类别", "bvid"]
    
    for video in search_result["result"]:
        # 转换发布时间
        pubdate = datetime.fromtimestamp(video["pubdate"]).strftime("%Y/%m/%d")
        
        # 将标题转换为Markdown链接格式
        title_link = f"[{video['title']}]({video['arcurl']})"
        
        table_data.append([
            pubdate,
            title_link,
            video["author"],
            video["duration"],
            video["play"],
            video["like"],
            video["typename"],
            video["bvid"]
        ])
    
    # 使用 tabulate 生成 Markdown 表格
    return tabulate(table_data, headers=headers, tablefmt="pipe")

@mcp.tool("get_video_subtitle", description="获取bilibili视频的字幕，需提供视频BV号，支持 txt/srt/raw 格式。结果自动保存到文件（避免文本截断），返回文件路径")
async def get_video_subtitle(bvid: str, format: str = "txt", output_dir: str = "") -> str:
    """
    bvid: 视频BV号
    format: 字幕格式，txt(纯文本，默认)/srt(带时间戳)/raw(原始时间戳数据)
    output_dir: 字幕文件保存目录，默认当前目录
    """
    v = video.Video(bvid=bvid, credential=credential)
    vinfo = await v.get_info()
    title = vinfo.get("title", bvid)
    cid = await v.get_cid(page_index=0)
    info = await v.get_player_info(cid=cid)
    json_files = info.get("subtitle", {}).get("subtitles", [])

    target_subtitle = None
    for subtitle in json_files:
        if subtitle.get("lan") == "ai-zh":
            target_subtitle = subtitle
            break

    if not target_subtitle:
        import logging
        url_res = await v.get_download_url(cid=cid)
        audio_arr = url_res.get('dash', {}).get('audio', [])
        if not audio_arr:
            logging.warning(f"[{bvid}] 字幕获取失败: 无 AI 字幕且没有可用音频流，可用字幕列表: {[(s.get('lan'), s.get('lang')) for s in json_files]}")
            return "没有找到AI生成的中文字幕"

        audio = audio_arr[-1]
        all_urls = [audio['baseUrl']] + audio.get('backupUrl', [])
        audio_url = ''
        for u in all_urls:
            if '.mcdn.bilivideo.cn' in u:
                audio_url = u
                break
        if not audio_url:
            audio_url = audio['baseUrl']

        try:
            return await get_audio_subtitle_async(audio_url, format)
        except Exception:
            logging.warning(
                f"[{bvid}] 字幕获取失败: 无 AI 字幕且 ASR 回退失败，"
                f"可用字幕列表: {[(s.get('lan'), s.get('lang')) for s in json_files]}，"
                f"音轨数: {len(audio_arr)}，选用音频: {audio_url}",
                exc_info=True,
            )
            raise

    subtitle_url = target_subtitle["subtitle_url"]
    if not subtitle_url.startswith(('http://', 'https://')):
        subtitle_url = f"https:{subtitle_url}"

    async with aiohttp.ClientSession() as session:
        async with session.get(subtitle_url) as response:
            subtitle_content = await response.json()
            if "body" not in subtitle_content:
                return str(subtitle_content)

            if format == "srt":
                def _format_ts(seconds: float) -> str:
                    ms = int(round(seconds * 1000))
                    h = ms // 3600000
                    m = ms // 60000 % 60
                    s = ms // 1000 % 60
                    milli = ms % 1000
                    return f"{h:02d}:{m:02d}:{s:02d}.{milli:03d}"

                lines = []
                for item in subtitle_content["body"]:
                    start = _format_ts(item["from"])
                    end = _format_ts(item["to"])
                    lines.append(f"[{start}_{end}]{item['content']}")
                text = "\n".join(lines)
            elif format == "raw":
                text = str(subtitle_content["body"])
            else:
                text = "\n".join(item["content"] for item in subtitle_content["body"])

            safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in title)[:100]
            ext = "srt" if format == "srt" else "txt"
            out_dir = output_dir or os.getcwd()
            os.makedirs(out_dir, exist_ok=True)
            fname = f"{bvid}_{safe_title}.{ext}" if safe_title else f"{bvid}.{ext}"
            fpath = os.path.join(out_dir, fname)
            with open(fpath, "w", encoding="utf-8") as fp:
                fp.write(text)
            return f"字幕已保存: {fpath} ({len(text)} 字符)"

@mcp.tool("get_video_info", description="获取bilibili视频信息，需提供视频BV号")
async def get_video_info(bvid: str) -> dict:
    """
    bvid: 视频BV号
    """
    v = video.Video(bvid=bvid, credential=credential)
    info = await v.get_info()
    return info

@mcp.tool("get_media_subtitle", description="获取媒体文件的AI中文字幕，需提供媒体文件URL")
async def get_media_subtitle(url: str) -> dict:
    """
    url: 媒体文件URL
    """
    asr_data = await get_audio_subtitle_async(url)
    return asr_data

@mcp.tool("download_bilibili_audio", description="下载B站视频的音频到本地文件，返回文件路径")
async def download_bilibili_audio(bvid: str, output_dir: str = "") -> str:
    """
    bvid: 视频BV号
    output_dir: 输出目录（默认当前目录）
    """
    import os
    v = video.Video(bvid=bvid, credential=credential)
    info = await v.get_info()
    title = info.get("title", bvid)
    cid = await v.get_cid(page_index=0)
    url_res = await v.get_download_url(cid=cid)
    audio_arr = url_res.get('dash', {}).get('audio', [])
    if not audio_arr:
        return "没有找到音频流"

    audio = audio_arr[-1]
    all_urls = [audio['baseUrl']] + audio.get('backupUrl', [])
    audio_url = ''
    for u in all_urls:
        if '.mcdn.bilivideo.cn' in u:
            audio_url = u
            break
    if not audio_url:
        audio_url = audio['baseUrl']

    safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in title)[:80]
    out_dir = output_dir or os.getcwd()
    os.makedirs(out_dir, exist_ok=True)
    output_path = os.path.join(out_dir, f"{safe_title}.m4a")

    import requests as sync_requests
    resp = sync_requests.get(audio_url, headers={
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.bilibili.com",
    }, timeout=300)
    resp.raise_for_status()

    with open(output_path, "wb") as f:
        f.write(resp.content)

    return f"音频已保存: {output_path} ({os.path.getsize(output_path) / 1024 / 1024:.1f}MB)"

@mcp.tool("transcribe_bilibili", description="下载B站视频音频并用Whisper转写为带时间戳的文本")
async def transcribe_bilibili(bvid: str, model_size: str = "base") -> str:
    """
    bvid: 视频BV号
    model_size: Whisper模型大小 (tiny/base/small/medium/large-v3, 默认base)
    """
    from faster_whisper import WhisperModel
    import os, tempfile

    v = video.Video(bvid=bvid, credential=credential)
    info = await v.get_info()
    title = info.get("title", bvid)
    cid = await v.get_cid(page_index=0)
    url_res = await v.get_download_url(cid=cid)
    audio_arr = url_res.get('dash', {}).get('audio', [])
    if not audio_arr:
        return "没有找到音频流"
    audio = audio_arr[-1]
    audio_url = audio['baseUrl']

    tmp = tempfile.NamedTemporaryFile(suffix=".m4a", delete=False)
    tmp_path = tmp.name
    import requests as sync_requests
    resp = sync_requests.get(audio_url, headers={
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.bilibili.com",
    }, timeout=300)
    resp.raise_for_status()
    tmp.write(resp.content)
    tmp.close()

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(tmp_path, language="zh")

    lines = []
    for seg in segments:
        start = f"{int(seg.start // 60):02d}:{seg.start % 60:05.2f}"
        end = f"{int(seg.end // 60):02d}:{seg.end % 60:05.2f}"
        lines.append(f"[{start} -> {end}] {seg.text.strip()}")

    os.unlink(tmp_path)
    result = "\n".join(lines)
    return f"## {title}\n\n{result}"
@mcp.tool("save_video_subtitle", description="获取B站视频字幕并直接保存到文件（避免截断），返回文件路径")
async def save_video_subtitle(bvid: str, output_dir: str = "", format: str = "txt") -> str:
    """
    bvid: 视频BV号
    output_dir: 输出目录，默认当前目录
    format: 字幕格式，txt(纯文本)/srt(带时间戳)
    """
    v = video.Video(bvid=bvid, credential=credential)
    cid = await v.get_cid(page_index=0)
    info = await v.get_player_info(cid=cid)
    json_files = info.get("subtitle", {}).get("subtitles", [])
    vinfo = await v.get_info()
    title = vinfo.get("title", bvid)

    target_subtitle = None
    for subtitle in json_files:
        if subtitle.get("lan") == "ai-zh":
            target_subtitle = subtitle
            break

    if not target_subtitle:
        return "无AI字幕"

    subtitle_url = target_subtitle["subtitle_url"]
    if not subtitle_url.startswith(('http://', 'https://')):
        subtitle_url = f"https:{subtitle_url}"

    async with aiohttp.ClientSession() as session:
        async with session.get(subtitle_url) as response:
            data = await response.json()
            if "body" not in data:
                return str(data)

            if format == "srt":
                def _ts(s): 
                    ms = int(round(s * 1000))
                    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"
                text = "\n".join(f"[{_ts(it['from'])}_{_ts(it['to'])}]{it['content']}" for it in data["body"])
            else:
                text = "\n".join(it["content"] for it in data["body"])

    safe = "".join(c if c.isalnum() or c in " _-" else "_" for c in title)[:100]
    d = output_dir or os.getcwd()
    os.makedirs(d, exist_ok=True)
    fpath = os.path.join(d, f"{bvid}_{safe}.txt")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(text)
    return f"已保存: {fpath} ({len(text)}字符)"

if __name__ == "__main__":
    mcp.run(transport=os.getenv('MCP_TRANSPORT', 'stdio'))
