#!/usr/bin/env python3
"""
YouTube Content Machine
Automated video creation: Topic → Script → Voice → Images → Video → Upload

Usage:
  python main.py "أغرب جرائم في التاريخ السعودي"
  python main.py "حقيقة مثلث برمودا" --format short
  python main.py "أسرار الفضاء" --format long --upload --privacy unlisted
  python main.py --batch topics.txt
  python main.py --resume temp/20260412_120000_topic/
"""

import argparse
import asyncio
import sys

from config import Config
from models.script import Language, VideoFormat
from pipeline.orchestrator import PipelineOrchestrator


def main():
    parser = argparse.ArgumentParser(
        description="YouTube Content Machine - Automated Video Creator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py "أغرب 10 أماكن في العالم" --format long
  python main.py "هل تعلم؟" --format short
  python main.py --batch topics.txt --format long --upload
  python main.py --resume temp/20260412_120000_topic/
        """,
    )

    parser.add_argument(
        "topic",
        nargs="?",
        help="Video topic (Arabic or English)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["short", "long"],
        default="long",
        help="Video format: short (YouTube Shorts) or long (default: long)",
    )
    parser.add_argument(
        "--language", "-l",
        choices=["ar", "en"],
        default="ar",
        help="Content language (default: ar)",
    )
    parser.add_argument(
        "--upload", "-u",
        action="store_true",
        help="Upload to YouTube after creation",
    )
    parser.add_argument(
        "--privacy", "-p",
        choices=["public", "unlisted", "private"],
        default="private",
        help="YouTube privacy status (default: private)",
    )
    parser.add_argument(
        "--resume", "-r",
        type=str,
        help="Resume from a previous run (provide work directory path)",
    )
    parser.add_argument(
        "--batch", "-b",
        type=str,
        help="Path to file with one topic per line for batch processing",
    )

    args = parser.parse_args()

    # Load config
    config = Config.load()
    errors = config.validate()
    if errors and not args.resume:
        print("Configuration errors:")
        for e in errors:
            print(f"  - {e}")
        print("\nCopy .env.example to .env and fill in your API keys.")
        sys.exit(1)

    fmt = VideoFormat(args.format)
    language = Language(args.language)
    orchestrator = PipelineOrchestrator(config)

    print("=" * 50)
    print("  YouTube Content Machine")
    print("=" * 50)

    if args.resume:
        # Resume mode
        asyncio.run(orchestrator.run(
            topic="",
            fmt=fmt,
            language=language,
            upload=args.upload,
            privacy=args.privacy,
            resume_dir=args.resume,
        ))
    elif args.batch:
        # Batch mode
        with open(args.batch, "r", encoding="utf-8") as f:
            topics = [line.strip() for line in f if line.strip() and not line.startswith("#")]

        print(f"Batch mode: {len(topics)} topics\n")
        for i, topic in enumerate(topics, 1):
            print(f"\n{'='*50}")
            print(f"  Video {i}/{len(topics)}: {topic}")
            print(f"{'='*50}")
            try:
                asyncio.run(orchestrator.run(
                    topic=topic,
                    fmt=fmt,
                    language=language,
                    upload=args.upload,
                    privacy=args.privacy,
                ))
            except Exception as e:
                print(f"\nFailed on topic '{topic}': {e}")
                print("Continuing with next topic...\n")

        print(f"\nBatch complete! Processed {len(topics)} topics.")
    elif args.topic:
        # Single topic mode
        asyncio.run(orchestrator.run(
            topic=args.topic,
            fmt=fmt,
            language=language,
            upload=args.upload,
            privacy=args.privacy,
        ))
    else:
        # Interactive mode
        print("\nNo topic provided. Enter a topic:")
        topic = input("> ").strip()
        if not topic:
            print("No topic entered. Exiting.")
            sys.exit(0)

        asyncio.run(orchestrator.run(
            topic=topic,
            fmt=fmt,
            language=language,
            upload=args.upload,
            privacy=args.privacy,
        ))


if __name__ == "__main__":
    main()
