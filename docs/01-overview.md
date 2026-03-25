# Project Overview

## What is this?

Smartbox Media Enhancement is an automated image quality detection and upscaling pipeline built as a Proof of Concept (POC) for the Smartbox marketing and Digital Asset Management (DAM) team.

The system automatically finds product images that are too small, enhances them using AI-powered super-resolution, and records the results in a database — all triggered from n8n with a single click.

## The Problem it Solves

The Smartbox DAM library contains product images of varying quality. Many images are below 1000px in width or height — too small for modern marketing use (web banners, print, large-format displays). Manually identifying and upscaling these images is time-consuming and inconsistent.

This pipeline:
- Automatically scans a folder of images
- Identifies any image below the 1000px quality threshold
- Upscales it 4x using Real-ESRGAN (AI super-resolution, not simple bicubic stretching)
- Saves the enhanced version with a standardised filename
- Records full before/after metadata in Postgres

## What it Does NOT Do

- It does not touch images that already meet the 1000px threshold
- It does not overwrite originals — inputs and outputs are in separate directories
- It does not perform colour correction, cropping, or any other manipulation
- It does not upload to any external DAM — that is a future integration step

## Current Status

**Working POC** running locally on Windows 11 with:
- n8n as the workflow trigger (already in use at Smartbox)
- FastAPI serving the processing API
- Celery handling async upscaling jobs
- Real-ESRGAN running on CPU (NVIDIA GTX 1650 present but not used — see [Image Enhancement](05-image-enhancement.md) for why)
- Postgres and Redis running via Docker

## Intended Outcome

A demo-ready system that shows the full pipeline end-to-end:
1. n8n trigger fires
2. Low-res images are detected
3. Enhanced images appear in `images/output/`
4. Metadata (original size, enhanced size, processing time) queryable via API
5. Before/after comparison visible in file explorer
