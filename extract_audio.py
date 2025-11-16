#!/usr/bin/env python3
"""
Universal media downloader for YouTube and direct download links.
AUDIO ONLY VERSION (extracts audio from videos)
"""

import argparse
import os
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    print("[!] yt-dlp is not installed. Install with: python -m pip install -U yt-dlp")
    sys.exit(1)

DEFAULT_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

def is_youtube_url(url):
    """Check if URL is a YouTube link."""
    yt_domains = ['youtube.com', 'youtu.be', 'm.youtube.com', 'music.youtube.com']
    try:
        parsed = urllib.parse.urlparse(url)
        return any(domain in parsed.netloc for domain in yt_domains)
    except:
        return False

def download_direct_link(url, output_dir="."):
    """Download direct media links using urllib."""
    try:
        print(f"[*] Direct download from: {url}")

        # Extract filename from URL
        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path)
        if not filename or filename == '/':
            filename = f"download_{int(time.time())}.mp4"

        # Remove extension and add _audio suffix
        name_without_ext = os.path.splitext(filename)[0]

        # --- MODIFICATION: Ensure UNIQUE filenames ----
        output_filename = f"{name_without_ext}_audio.mp3"
        base_name = name_without_ext

        counter = 1
        while os.path.exists(os.path.join(output_dir, output_filename)):
            output_filename = f"{base_name}_audio_{counter}.mp3"
            counter += 1
        # ------------------------------------------------

        output_path = os.path.join(output_dir, output_filename)

        # Download the file
        req = urllib.request.Request(url, headers={'User-Agent': DEFAULT_USER_AGENT})

        print(f"[i] Downloading to: {output_filename}")
        with urllib.request.urlopen(req, timeout=30) as response:
            total_size = response.headers.get('Content-Length')
            if total_size:
                total_size = int(total_size)
                print(f"[i] File size: {total_size / (1024*1024):.2f} MB")

            # Download to temp file first
            temp_path = output_path + ".tmp"
            with open(temp_path, 'wb') as f:
                downloaded = 0
                chunk_size = 8192
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size:
                        percent = (downloaded / total_size) * 100
                        print(f"\r[i] Progress: {percent:.1f}%", end='', flush=True)
            print()

        # Use ffmpeg to extract audio
        print("[*] Extracting audio with ffmpeg...")
        import subprocess
        result = subprocess.run([
            'ffmpeg', '-i', temp_path,
            '-vn', '-acodec', 'libmp3lame', '-q:a', '2',
            output_path, '-y'
        ], capture_output=True, text=True)

        if result.returncode == 0:
            os.remove(temp_path)
            print(f"[✓] Successfully downloaded and extracted audio: {output_filename}")
            return True
        else:
            print(f"[!] FFmpeg error: {result.stderr}")
            os.rename(temp_path, output_path.replace('_audio.mp3', '.mp4'))
            print(f"[i] Original file saved (audio extraction failed)")
            return True

    except Exception as e:
        print(f"[x] Direct download failed: {e}")
        return False

def build_ydl_opts(fmt_ext="mp4", cookiefile=None, extractor_args=None,
                   prefer_hls=False, quiet=False):
    if prefer_hls:
        format_selector = "bestaudio"
    else:
        format_selector = "bestaudio"

    opts = {
        "format": format_selector,
        "outtmpl": "%(title)s_audio.%(ext)s",
        "merge_output_format": fmt_ext,
        "noplaylist": True,
        "ignoreerrors": True,
        "quiet": quiet,
        "no_warnings": False,
        "http_headers": {"User-Agent": DEFAULT_USER_AGENT},
        "ffmpeg_location": "ffmpeg",
        "continuedl": True,
        "concurrent_fragment_downloads": 4,
        "fragment_retries": 5,
        "retries": 3,
    }

    if cookiefile:
        opts["cookiefile"] = cookiefile

    if extractor_args:
        opts["extractor_args"] = extractor_args

    return opts

def is_sabr_only(info):
    """Detect SABR-only responses (no playable formats, only images)."""
    if not info:
        return True
    formats = info.get("formats") or []
    playable = [f for f in formats if f.get("vcodec") != "none" or f.get("acodec") != "none"]
    return len(playable) == 0

def try_download_youtube(url, cookiefile=None, po_token=None, prefer_hls=False, fmt_ext="mp4", quiet=False):
    attempts = []

    if cookiefile:
        attempts.append({"label": "cookiefile", "cookiefile": cookiefile, "extractor_args": None, "prefer_hls": prefer_hls})
    if po_token:
        attempts.append({"label": "po_token", "cookiefile": None, "extractor_args": {"youtube": {"po_token": po_token}}, "prefer_hls": prefer_hls})

    attempts.extend([
        {"label": "player=tv", "cookiefile": None, "extractor_args": {"youtube": {"player-client": "tv"}}, "prefer_hls": False},
        {"label": "player=web_safari (HLS)", "cookiefile": None, "extractor_args": {"youtube": {"player-client": "web_safari"}}, "prefer_hls": True},
        {"label": "default", "cookiefile": None, "extractor_args": None, "prefer_hls": False},
    ])

    overall_success = False
    for a in attempts:
        print(f"\n[*] Attempting: {a['label']} (prefer_hls={a['prefer_hls']})")
        ydl_opts = build_ydl_opts(fmt_ext=fmt_ext, cookiefile=a["cookiefile"],
                                  extractor_args=a["extractor_args"], prefer_hls=a["prefer_hls"], quiet=quiet)
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if is_sabr_only(info):
                    print(f"[!] SABR-only detected for attempt {a['label']} — trying next fallback.")
                    continue
                print(f"[i] Selected attempt '{a['label']}' for download. Video title: {info.get('title')}")
                ydl.download([url])
                overall_success = True
                break
        except Exception as e:
            print(f"[!] Exception during attempt {a['label']}: {e}")
        time.sleep(1.2)

    if not overall_success:
        print("[x] All YouTube attempts failed.")
    return overall_success

def main():
    parser = argparse.ArgumentParser(description="Universal media downloader for YouTube and direct links.")
    parser.add_argument("url_or_file", nargs="?", default="links.txt", help="URL or path to txt file (default: links.txt)")
    parser.add_argument("--cookiefile", "-c", help="Path to cookies.txt file", default=None)
    parser.add_argument("--po-token", "-p", help="PO token string", default=None)
    parser.add_argument("--format-ext", "-e", help="Output format (mp4/mkv/webm)", default="mp4")
    parser.add_argument("--prefer-hls", action="store_true", help="Prefer HLS/SABR")
    parser.add_argument("--list-formats", "-l", action="store_true", help="List available formats for first URL")
    parser.add_argument("--quiet", action="store_true", help="Suppress verbose output")
    args = parser.parse_args()

    # Load URLs
    urls = []
    if os.path.exists(args.url_or_file):
        with open(args.url_or_file, "r", encoding="utf-8") as f:
            urls = [line.strip() for line in f if line.strip()]
    else:
        urls = [args.url_or_file]

    if not urls:
        print("[!] No URLs found.")
        return

    # List formats if requested (only for YouTube)
    if args.list_formats:
        print("[*] Listing formats for first URL")
        if is_youtube_url(urls[0]):
            with yt_dlp.YoutubeDL(build_ydl_opts(fmt_ext=args.format_ext, cookiefile=args.cookiefile,
                                                extractor_args=({"youtube": {"po_token": args.po_token}} if args.po_token else None),
                                                prefer_hls=args.prefer_hls, quiet=args.quiet)) as ydl:
                info = ydl.extract_info(urls[0], download=False)
                if is_sabr_only(info):
                    print("[!] SABR-only detected — only images available.")
                else:
                    ydl.print_formats(info)
        else:
            print("[!] Format listing only available for YouTube URLs")
        return

    # Download all URLs
    overall_success = 0
    failed = []
    for url in urls:
        print("\n" + "="*60)
        print(f"[>] Processing: {url}")

        # Determine if YouTube or direct link
        if is_youtube_url(url):
            print("[i] Detected: YouTube URL")
            success = try_download_youtube(url, cookiefile=args.cookiefile, po_token=args.po_token,
                                   prefer_hls=args.prefer_hls, fmt_ext=args.format_ext, quiet=args.quiet)
        else:
            print("[i] Detected: Direct download link")
            success = download_direct_link(url)

        if success:
            overall_success += 1
        else:
            failed.append(url)

    print("\n" + "="*60)
    print(f"Finished. Succeeded: {overall_success}/{len(urls)}")
    if failed:
        print("Failed URLs:")
        for u in failed:
            print(" -", u)

if __name__ == "__main__":
    main()
