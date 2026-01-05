import json
import requests
import os
import logging

# --- Configuration ---
INPUT_JSON = "./out2/section_content.json"
OUTPUT_JSON = "./out2/section_content.json"  # Save back to the same file
OLLAMA_BASE_URL = "http://localhost:11434"
MODEL_NAME = "qwen3-vl:32b-instruct-q4_K_M"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def format_tables_for_prompt(table_names, table_data):
    """테이블들을 프롬프트용 텍스트로 변환"""
    if not table_names:
        return ""
    
    formatted = "\n\n### 테이블:\n"
    for i, name in enumerate(table_names):
        formatted += f"\n**{name}:**\n"
        if i < len(table_data):
            # 테이블의 각 행을 연결
            table_rows = table_data[i]
            formatted += "\n".join(table_rows[:50])  # 최대 50행까지만
            if len(table_rows) > 50:
                formatted += f"\n... (총 {len(table_rows)}개 행)"
        formatted += "\n"
    
    return formatted

def generate_summary(section_data):
    """섹션 데이터(content + tables + images)를 기반으로 한국어 요약 생성"""
    
    section_title = section_data.get('title', 'Unknown')
    section_id = section_data.get('section_id', 'Unknown')
    content = section_data.get('content_md', '')
    table_names = section_data.get('section_table_list', [])
    table_data = section_data.get('section_table', [])
    image_names = section_data.get('section_image_name_list', [])
    images_base64 = section_data.get('section_image', [])
    
    # 콘텐츠가 너무 짧으면 그대로 반환
    total_content_length = len(content) + sum(len(str(t)) for t in table_data)
    if total_content_length < 200:
        return content if content else "(내용 없음)"
    
    # 프롬프트 구성
    prompt = f"""당신은 NVMe 규격 문서 전문가입니다.

섹션: {section_id} - {section_title}

아래 내용을 검토하고 한국어로 3-5문장으로 요약해주세요.
목적, 주요 기능, 데이터 구조, 요구사항에 초점을 맞춰주세요.

### 본문:
{content[:10000]}

{format_tables_for_prompt(table_names, table_data)}

### 이미지:
"""
    
    if image_names:
        prompt += f"{len(image_names)}개의 이미지/다이어그램이 포함되어 있습니다: {', '.join(image_names)}\n"
    else:
        prompt += "이미지 없음\n"
    
    prompt += "\n요약 (한국어, 3-5문장):"
    
    # Vision 모델을 위한 payload 구성
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_ctx": 32768
        }
    }
    
    # 이미지가 있으면 추가 (최대 3개까지)
    if images_base64:
        payload["images"] = images_base64[:3]  # Vision 모델은 보통 여러 이미지 지원
        logger.info(f"  Including {min(len(images_base64), 3)} images in summary request")
    
    try:
        response = requests.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=600)
        response.raise_for_status()
        return response.json().get("response", "").strip()
    except Exception as e:
        logger.error(f"요약 생성 실패: {e}")
        return "요약 생성 실패."

def main():
    logger.info("=== STEP 4: 한국어 요약 생성 (Content + Tables + Images) ===")
    
    if not os.path.exists(INPUT_JSON):
        logger.error("입력 JSON 파일이 없습니다.")
        return

    with open(INPUT_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    total_sections = len(data)
    processed = 0
    
    for i, section in enumerate(data):
        t = section.get('title', 'Unknown')
        id = section.get('section_id', 'Unknown')
        start_page = section.get('start_page', 0)
        
        # 첫 장과 25페이지부터 끝까지만 처리
        if start_page > 1 and start_page < 25:
            logger.info(f"[{i+1}/{total_sections}] 건너뛰기: {id}:{t} (Page {start_page})")
            continue
        
        # 이미 요약된 경우 건너뛰기
        if section.get('summary'):
            logger.info(f"[{i+1}/{total_sections}] 이미 요약됨: {id}:{t}")
            continue

        # 요약 생성
        logger.info(f"[{i+1}/{total_sections}] 요약 생성 중: {id}:{t}")
        
        # 섹션 정보 출력
        num_tables = len(section.get('section_table_list', []))
        num_images = len(section.get('section_image_name_list', []))
        logger.info(f"  -> Tables: {num_tables}, Images: {num_images}")
        
        section['summary'] = generate_summary(section)
        processed += 1
        
        # 진행 상황 저장 (10개마다)
        if processed % 10 == 0:
            temp_file = OUTPUT_JSON + ".tmp"
            try:
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                os.replace(temp_file, OUTPUT_JSON)
                logger.info(f"중간 저장 완료: {processed}개 섹션 처리됨")
            except Exception as e:
                logger.error(f"저장 실패: {e}")

    # 최종 저장
    try:
        with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        logger.info(f"완료. 모든 요약이 {OUTPUT_JSON}에 저장되었습니다.")
        logger.info(f"총 {processed}개 섹션 처리됨")
    except Exception as e:
        logger.error(f"최종 저장 실패: {e}")

if __name__ == "__main__":
    main()
