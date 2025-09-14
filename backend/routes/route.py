import os
import logging
import io

from datetime import datetime, timedelta, timezone
from werkzeug.utils import secure_filename
from PIL import Image
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, request, jsonify, send_from_directory, current_app, make_response

from config import BaseConfig
from auth_decorator import token_required
from services.weather_service import get_sea_weather_by_seapostid, get_weather_by_coordinates
from services.lunar_tide_cycle_info import get_tide_cycle, calculate_moon_phase
from services.openai_assistant import assistant_talk_request, assistant_talk_get
from utils import allowed_file, optimize_image, success_response, error_response, custom_sort_key
from utils import convert_list_to_string, format_firebase_date

# Firebase
from services.firebase_service import get_firebase_service
from services import firebase_document as fb_doc
from services import firebase_schemas as schemas
from utils.memory_cache import get_fish_species_data, get_tidal_observations_data, get_fishing_places_data

def set_route(app: Flask, model, device):
    # Firebase 서비스 초기화
    firebase_service = get_firebase_service()

    # Base Page
    @app.route('/')
    def hello():
        return 'Welcome to SNAPISH'

    # 물떼 정보 받아오기
    @app.route('/api/tide-cycles', methods=['GET'])
    def get_tide_cycles_info():
        now_date = request.args.get('nowdate')
        if not now_date:
            return error_response("'nowdate' 파라미터가 필요합니다.",
                                "Bad Request",
                                400)
        try:
            parsed_date = datetime.strptime(now_date, "%Y-%m-%d")
        except ValueError:
            return error_response("Invalid date format. Use YYYY-MM-DD",
                                "Bad Request",
                                400)

        try:
            lunar_date, seohae, other = get_tide_cycle(parsed_date)
            moon_phase = calculate_moon_phase(parsed_date)
            
            json_result = {
                "lunar_date": lunar_date,
                "seohae": seohae,
                "other": other,
                "moon_phase": moon_phase,
            }
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    json_result)

        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                  "Internal server error",
                                  500)
        

    @app.route('/api/signup', methods=['POST', 'GET'])
    def signup():
        data = request.get_json()
        if not data:
            return error_response("잘못된 요청입니다.",
                                  "Bad Request : Invalid JSON",
                                  400)

        try:
            # Firebase Auth에서 생성된 사용자의 ID Token과 username 받기
            id_token = data.get('idToken')
            username = data.get('username')

            if not id_token or not username:
                return error_response("잘못된 요청입니다.",
                                    "Bad Request : idToken and username required",
                                    400)

            # Firebase ID Token 검증
            try:
                decoded_token = firebase_service.verify_id_token(id_token)
                firebase_uid = decoded_token['uid']
                email = decoded_token.get('email')
            except Exception as token_error:
                return error_response("유효하지 않은 토큰입니다.",
                                    f"Invalid Token: {str(token_error)}",
                                    401)

            # Firebase에서 username 중복 확인
            existing_users_by_username = fb_doc.find_user_by_username(username)
            if existing_users_by_username:
                return error_response("이미 사용 중인 아이디입니다.", "Conflicted : Username already exists", 409)

            # Firestore users 컬렉션에 사용자 정보 저장 (Firebase UID를 문서 ID로 사용)
            user_data = schemas.create_user_schema(username, email)

            # Firebase UID를 문서 ID로 사용하여 사용자 정보 저장
            fb_doc.create_user(user_data, firebase_uid)

            return success_response("요청이 성공적으로 처리되었습니다.",
                                    None,
                                    201)
        except Exception as e:
            return error_response("서버 오류",
                                  f"Internal Server Error: {str(e)}",
                                  500)
            

    @app.route('/api/login', methods=['POST'])
    def login():
        data = request.get_json()
        id_token = data.get('idToken')  # Firebase ID Token

        if not id_token:
            return error_response("Firebase ID Token이 필요합니다.",
                                  "Bad Request",
                                  400)

        try:
            # Firebase ID Token 검증
            decoded_token = firebase_service.verify_id_token(id_token)
            firebase_uid = decoded_token['uid']
            username=decoded_token.get('name')
            email = decoded_token.get('email')

            # 응답 데이터 구성
            success_login_data = {
                'message': '로그인 성공',
                'token': id_token,  # Firebase ID Token을 그대로 사용
                'user': {
                    'user_id': firebase_uid,  # Firebase UID 사용
                    'username': username,
                    'email': email,
                }
            }

            return success_response("요청이 성공적으로 처리되었습니다", success_login_data)

        except Exception as e:
            return error_response("로그인 실패: ID Token 검증에 실패했습니다.",
                                  "Unauthorized",
                                  401)
            
    @app.route("/api/auth/token", methods=["GET"])
    def check_token():
        token = request.headers.get("Authorization", "").split("Bearer ")[-1]

        if not token:
            return jsonify({"valid": False}), 200

        try:
            # Firebase ID Token 검증
            decoded_token = firebase_service.verify_id_token(token)
            return jsonify({"valid": True}), 200  # 유효함
        except Exception:
            return jsonify({"valid": False}), 200  # 잘못된 토큰
            
    @app.route('/api/auth/token/refresh', methods=['POST'])
    def refresh_token():
        # Firebase는 클라이언트 SDK에서 자동으로 토큰 갱신을 처리합니다.
        # 이 엔드포인트는 호환성을 위해 유지하지만, 클라이언트에서 Firebase SDK를 사용하여 토큰을 갱신해야 합니다.
        return error_response("Firebase Auth를 사용하세요. 클라이언트에서 Firebase SDK로 토큰을 갱신하세요.",
                              "Not Implemented",
                              501)

    # predict API
    @app.route('/api/predict', methods=['POST'])
    @token_required
    def predict(user_id):
        if 'image' in request.files:
            file = request.files['image']
            # 파일 이름이 비어있는지 먼저 확인
            if file.filename == '':
                return error_response("파일이 선택되지 않았습니다.",
                                        "Method Not Allowed",
                                        405)
            # 파일 타입 검증
            if not allowed_file(file.filename):
                return error_response("지원하지 않는 파일 형식입니다.",
                                        "Unsupported Media Type",
                                        415)
            try:
                img = Image.open(file.stream).convert('RGB')
            except Exception as e:
                return error_response("요청 파일을 처리할 수 없습니다",
                                        "Bad Request",
                                        400)

        # 이미지 최적화
        try:
            img = optimize_image(img)
        except Exception as e:
            return error_response("요청 파일을 처리할 수 없습니다",
                                "Bad Request",
                                400)

        try:
            results = model(img, exist_ok=True, device=device)
        except Exception as e:
            return error_response("AI 모델 예측 중 오류가 발생했습니다",
                                "Internal Server Error",
                                500)
        detections = []
        detected_species = None

        with app.app_context():
            for result in results:  # Iterate over results
                for cls, conf, bbox in zip(result.boxes.cls, result.boxes.conf, result.boxes.xyxy):
                    if float(conf) > current_app.config["CONF_SCORE"]:
                        # AI 모델의 class index를 species_id로 사용 (0=감성돼, 1=대구, ...)
                        model_class_id = int(cls)
                        # 메모리에서 FishSpecies 조회 (Firebase 대신)
                        try:
                            fish_species_data = get_fish_species_data()
                            fish_species = fish_species_data.get(model_class_id) if fish_species_data else None
                            if fish_species:
                                detected_species = fish_species
                                fish_name = fish_species['name']
                                # Firebase에서는 prohibited_season이 객체 형태로 저장됨
                                prohibited_season = fish_species.get('prohibited_season', {})
                                prohibited_info = {
                                    'is_prohibited': fish_species.get('is_prohibited', False),
                                    'start_date': prohibited_season.get('start') if prohibited_season else None,
                                    'end_date': prohibited_season.get('end') if prohibited_season else None
                                }
                            else:
                                fish_name = '알 수 없는 물고기'
                                prohibited_info = {
                                    'is_prohibited': False,
                                    'start_date': None,
                                    'end_date': None
                                }
                        except Exception as e:
                            fish_name = '알 수 없는 물고기'
                            prohibited_info = {
                                'is_prohibited': False,
                                'start_date': None,
                                'end_date': None
                            }
                            fish_species = None

                        detections.append({
                            'label': fish_name,
                            'confidence': float(conf),
                            'species_id': fish_species.get('species_id') if fish_species else None,
                            'prohibited_info': prohibited_info,
                            'bbox': bbox.tolist()
                        })
                    
        detections.sort(key=lambda x: x['confidence'], reverse=True)

        # 금어기 여부 판단
        is_prohibited = False
        if detections and detections[0].get('prohibited_info'):
            prohibited_info = detections[0]['prohibited_info']
            if prohibited_info.get('is_prohibited'):
                # 현재 날짜가 금어기 기간에 해당하는지 확인
                from datetime import datetime
                current_date = datetime.now()
                current_month_day = f"{current_date.month:02d}/{current_date.day:02d}"

                start_date = prohibited_info.get('start_date')
                end_date = prohibited_info.get('end_date')

                if start_date and end_date:
                    # 연도를 넘어가는 경우 처리
                    if start_date > end_date:
                        is_prohibited = current_month_day >= start_date or current_month_day <= end_date
                    else:
                        is_prohibited = start_date <= current_month_day <= end_date

        # 검출 여부에 따라 if-else
        if detections:
            top_fish = detections[0]['label']
            try:
                assistant_request_id = assistant_talk_request(f"{top_fish}")
            except Exception as e:
                print(f"assistant_request_id 호출 실패 : {e}")
                assistant_request_id = None

        else:
            if not results[0].boxes.cls.size(0) :
                return error_response("물고기를 감지할 수 없습니다.",
                                        "Unprocessable Entity",
                                        422)
            else:
                return error_response("물고기를 감지할 수 없습니다.",
                                        "No content",
                                        204)
        try:
            # @token_required 데코레이터에서 이미 Firebase UID를 user_id로 전달받음
            # Firebase에서 사용자 조회
            current_user = fb_doc.get_user(user_id)

            if current_user:
                # Check if catchId is provided in the request
                catch_id = request.args.get('catchId')

                if not catch_id:
                    # Save new catch with Firebase Storage
                    task_id = firebase_service.generate_task_id()

                    # 이미지를 바이트로 변환
                    img_io = io.BytesIO()
                    img.save(img_io, format='JPEG')
                    img_data = img_io.getvalue()

                    # Firebase Storage에 원본/썸네일 업로드
                    image_urls = firebase_service.upload_images_with_thumbnail(
                        img_data, 'predicts', task_id, file.filename
                    )

                    # Firebase에 Catch 데이터 저장
                    user_ref = firebase_service.db.document(f'users/{current_user["id"]}')
                    catch_data = schemas.create_catch_schema(
                        user_ref=user_ref,
                        species_id=detected_species.get('species_id') if detected_species else None,
                        images=image_urls,
                        detections=detections,
                        task_id=task_id
                    )
                    catch_doc_id = fb_doc.create_catch(catch_data)
                    response_data = {
                        'id': catch_doc_id,
                        'detections': detections,
                        'imageUrl': image_urls['thumb_url'],  # 썸네일 URL 반환
                        'images': image_urls,  # 원본/썸네일 모두 포함
                        'assistant_request_id': assistant_request_id,
                        'isProhibited': is_prohibited  # 금어기 여부 추가
                    }
                    return success_response("요청이 성공적으로 처리되었습니다",
                                            response_data)
                    
                else:
                    # Update existing catch with Firebase Storage
                    existing_catch = fb_doc.get_catch(catch_id)
                    user_ref = firebase_service.db.document(f'users/{current_user["id"]}')
                    if existing_catch and existing_catch.get('user_ref') == user_ref:
                        # 기존 task_id 사용 또는 새로 생성
                        task_id = existing_catch.get('task_id') or firebase_service.generate_task_id()

                        # 이미지를 바이트로 변환
                        img_io = io.BytesIO()
                        img.save(img_io, format='JPEG')
                        img_data = img_io.getvalue()

                        # Firebase Storage에 원본/썸네일 업로드
                        image_urls = firebase_service.upload_images_with_thumbnail(
                            img_data, 'predicts', task_id, file.filename
                        )

                        # 기존 이미지 삭제 (만약 있다면)
                        if existing_catch.get('images'):
                            # 기존 Storage 이미지 삭제는 선택사항 (비용 고려)
                            pass

                        update_data = {
                            'detect_data': detections,
                            'images': image_urls,  # photo_url -> images 맵으로 변경
                            'task_id': task_id,
                            'catch_date': datetime.now(),
                            'last_updated': datetime.now()
                        }
                        fb_doc.update_catch(catch_id, update_data)
                        response_data = {
                            'id': catch_id,
                            'detections': detections,
                            'imageUrl': image_urls['thumb_url'],  # 썸네일 URL 반환
                            'images': image_urls,  # 원본/썸네일 모두 포함
                            'isProhibited': is_prohibited  # 금어기 여부 추가
                        }
                        return success_response("요청이 성공적으로 처리되었습니다",
                                                response_data)
                    else:
                        return error_response("요청한 정보를 찾을 수 없습니다.",
                                              "Not found : existed catch_id",
                                              404)
            else:
                raise Exception("토큰이 필요합니다.",
                                400)

        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                  "Internal Server Error",
                                  500)
            
        
    @app.route('/api/predict/chat', methods=['POST'])
    def assistant_talk_result():
        thread_id = request.form.get('thread_id')
        run_id = request.form.get('run_id')
        
        print(thread_id, run_id)
        
        try:
            formatted_text = assistant_talk_get(thread_id, run_id)
            
            print(formatted_text)
            
            if not formatted_text:
                return error_response("생성된 답변이 없습니다",
                                      "Not Found",
                                      404)
                
            return success_response("요청을 성공적으로 처리하였습니다",
                                    formatted_text)
                        
        except TimeoutError:
            return error_response("요청 시간이 초과되었습니다.",
                                "TimeOut",
                                408)
        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                  "Internal server error",
                                  500)

    @app.route('/api/profile', methods=['GET', 'PUT'])
    @token_required
    def profile(user_id):
        # Firebase에서 사용자 조회
        current_user = fb_doc.get_user(user_id)

        # TO-DO : Add login route
        if not current_user:
            return error_response("현재 세션에 로그인된 유저를 찾을 수 없습니다.",
                                  "Not Found",
                                  404)

        # 로그인 이후 Profile 표시 시, 사용
        if request.method == 'GET':
            try:
                user_data = {
                    'user_id': current_user['id'],
                    'username': current_user.get('username'),
                    'email': current_user.get('email'),
                    'full_name': current_user.get('full_name'),
                    'age': current_user.get('age'),
                    'avatar': current_user.get('avatar'),
                }
                return success_response("요청이 성공적으로 처리되었습니다.",
                                        user_data)
            except Exception as e:
                return error_response("요청 진행 중 오류가 발생하였습니다.",
                                      "Internal Server Error",
                                      500) 

        # 로그인 이후 Profile 페이지에서 프로필 변경 시 사용
        elif request.method == 'PUT':
            data = request.get_json()
            # 기존 Form과 다른 형태거나, 데이터가 없는 경우
            if not data:
                return error_response("잘못된 요청입니다.",
                                      "Bad Request",
                                      400)

            # 비밀번호 검증 작업 수행 후, 데이터 업데이트
            try:
                update_data = {}

                if data.get('current_password') and data.get('new_password'):
                    if not check_password_hash(current_user.get('password_hash'), data['current_password']):
                        return error_response("현재 비밀번호가 일치하지 않습니다.",
                                              "Bad Request",
                                              400)

                    update_data['password_hash'] = generate_password_hash(data['new_password'])

                # 업데이트할 필드들
                if 'username' in data:
                    update_data['username'] = data['username']
                if 'email' in data:
                    update_data['email'] = data['email']
                if 'full_name' in data:
                    update_data['full_name'] = data['full_name']
                if 'age' in data:
                    update_data['age'] = data['age']

                # Firebase 업데이트
                if update_data:
                    firebase_service.update_document('users', user_id, update_data)

                return success_response("요청이 성공적으로 처리되었습니다.",
                                        None)

            except Exception as e:
                return error_response(f"서버 오류: {str(e)}",
                                      "Internal Server Error",
                                      500)
            

    @app.route('/api/catches', methods=['POST'])
    @token_required
    def create_catch(user_id):
        data = request.get_json()
        try:
            # Firebase에 Catch 데이터 저장 with user reference
            user_ref = firebase_service.db.document(f'users/{user_id}')
            catch_data = schemas.create_manual_catch_schema(
                user_ref=user_ref,
                photo_url=data.get('imageUrl'),
                detections=data.get('detections'),
                catch_date=datetime.strptime(data.get('catch_date'), '%Y-%m-%d')
            )
            catch_doc_id = firebase_service.create_document('catches', catch_data)

            new_catch_info = {
                        'id': catch_doc_id,
                        'imageUrl': catch_data['photo_url'],
                        'detections': catch_data['detect_data'],
                        'catch_date': format_firebase_date(catch_data['catch_date']),
                        'weight_kg': catch_data['weight_kg'],
                        'length_cm': catch_data['length_cm'],
                        'latitude': catch_data['latitude'],
                        'longitude': catch_data['longitude'],
                        'memo': catch_data['memo'],
                        'message': '성공적으로 추가되었습니다.'
                        }

            return success_response("요청이 성공적으로 처리되었습니다",
                                    new_catch_info)

        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다",
                                  "Internal Server Error",
                                  500)

    @app.route('/api/catches', methods=['GET'])
    @token_required
    def get_catches(user_id):
        try:
            # Firebase에서 사용자 확인
            current_user = fb_doc.get_user(user_id)
            if not current_user:
                return error_response("요청한 유저를 찾을 수 없습니다.",
                                  "User not found",
                                  404)

            # Firebase에서 사용자의 catches 조회 with user reference
            user_ref = firebase_service.db.document(f'users/{user_id}')
            catches = fb_doc.get_user_catches(user_id)
            catches_json = []
            for catch in catches:
                # 이미지 URL 처리 (기존 데이터 호환성)
                images = catch.get('images')
                if images and isinstance(images, dict):
                    # 새로운 형식: images 맵
                    image_url = images.get('thumb_url')
                    images_data = images
                else:
                    # 기존 형식: photo_url
                    image_url = catch.get('photo_url')
                    images_data = {'thumb_url': image_url, 'origin_url': image_url} if image_url else None

                catch_data = {
                    'id': catch['id'],
                    'imageUrl': image_url,  # 썸네일 URL 우선
                    'images': images_data,  # 원본/썸네일 모두 포함
                    'detections': catch.get('detect_data'),
                    'catch_date': format_firebase_date(catch.get('catch_date')),
                    'weight_kg': float(catch['weight_kg']) if catch.get('weight_kg') else None,
                    'length_cm': float(catch['length_cm']) if catch.get('length_cm') else None,
                    'latitude': float(catch['latitude']) if catch.get('latitude') else None,
                    'longitude': float(catch['longitude']) if catch.get('longitude') else None,
                    'memo': catch.get('memo')
                }
                catches_json.append(catch_data)

            # Fetch catch result that filtered by user_id
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    catches_json)
            
        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다",
                                  "Internal Server Error",
                                  500)

    @app.route('/api/catches/recent', methods=['GET'])
    @token_required
    def get_recent_catches(user_id):
        try:
            # Firebase에서 사용자 확인
            current_user = fb_doc.get_user(user_id)
            if not current_user:
                return error_response("요청한 유저를 찾을 수 없습니다.",
                                  "User not found",
                                  404)

            # Firebase에서 사용자의 catches 조회 with user reference
            user_ref = firebase_service.db.document(f'users/{user_id}')
            catches = fb_doc.get_user_catches(user_id)

            # Firebase Storage URLs만 필터링
            valid_catches = []
            for catch in catches:
                # Firebase Storage 이미지가 있는 catches만 필터링
                images = catch.get('images')
                if images and isinstance(images, dict) and images.get('thumb_url', '').startswith('https://storage.googleapis.com/'):
                    catch_data = {
                        'id': catch['id'],
                        'imageUrl': images.get('thumb_url'),  # 썸네일 URL
                        'images': images,  # 원본/썸네일 모두 포함
                        'detections': catch.get('detect_data'),
                        'catch_date': format_firebase_date(catch.get('catch_date')),
                        'weight_kg': float(catch['weight_kg']) if catch.get('weight_kg') else None,
                        'length_cm': float(catch['length_cm']) if catch.get('length_cm') else None,
                        'latitude': float(catch['latitude']) if catch.get('latitude') else None,
                        'longitude': float(catch['longitude']) if catch.get('longitude') else None,
                        'memo': catch.get('memo')
                    }
                    valid_catches.append(catch_data)

            # catch_date (Firebase timestamp) 기준으로 최신순 정렬 - 원본 catches에서 정렬
            def sort_key(catch):
                catch_date = catch.get('catch_date')
                if catch_date:
                    # Firebase timestamp인 경우 처리
                    if hasattr(catch_date, 'timestamp'):
                        return catch_date.timestamp()
                    elif hasattr(catch_date, 'seconds'):
                        # Firebase timestamp는 seconds와 nanoseconds를 가짐
                        nanoseconds = getattr(catch_date, 'nanoseconds', 0)
                        return catch_date.seconds + (nanoseconds / 1000000000)
                    elif isinstance(catch_date, (int, float)):
                        return catch_date
                return 0  # 최소값

            # 원본 catches 정렬 후 필터링
            catches.sort(key=sort_key, reverse=True)

            # 최신 20개만 반환 (성능 최적화)
            valid_catches = valid_catches[:20]

            # Fetch recent catches with Firebase Storage URLs only
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    valid_catches)

        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다",
                                  "Internal Server Error",
                                  500)

    @app.route('/api/catches/<catch_id>', methods=['PUT'])
    @token_required
    def update_catch(user_id, catch_id):
        data = request.get_json()
        try:
            # Firebase에서 catch 조회 - catch_id를 문자열로 변환
            catch = fb_doc.get_catch(str(catch_id))
            user_ref = firebase_service.db.document(f'users/{user_id}')
            if not catch or catch.get('user_ref') != user_ref:
                return error_response("요청에 부합하는 정보를 찾을 수 없습니다.",
                                      "Not Found",
                                      404)

            # 데이터 유효성 검사 및 업데이트 데이터 준비
            update_data = {}
            try:
                if 'weight_kg' in data:
                    weight = float(data['weight_kg']) if data['weight_kg'] is not None else None
                    if weight is not None and (weight < 0 or weight > 999.999):
                        return error_response("잘못된 요청입니다",
                                              "Error : Weight must be between 0 and 999.999 kg",
                                              400)
                    update_data['weight_kg'] = weight

                if 'length_cm' in data:
                    length = float(data['length_cm']) if data['length_cm'] is not None else None
                    if length is not None and (length < 0 or length > 999.99):
                        return error_response("잘못된 요청입니다",
                                              "Error : Length must be between 0 and 999.99 cm",
                                              400)
                    update_data['length_cm'] = length

                if 'latitude' in data:
                    lat = float(data['latitude']) if data['latitude'] is not None else None
                    if lat is not None and (lat < -90 or lat > 90):
                        return error_response("잘못된 요청입니다",
                                              "Error : Latitude must be between -90 and 90",
                                              400)
                    update_data['latitude'] = lat

                if 'longitude' in data:
                    lon = float(data['longitude']) if data['longitude'] is not None else None
                    if lon is not None and (lon < -180 or lon > 180):
                        return error_response("잘못된 요청입니다",
                                              "Error : Longitude must be between -180 and 180",
                                              400)
                    update_data['longitude'] = lon
                    
            except ValueError:
                return error_response("잘못된 요청입니다",
                                    "Error : Invalid numeric value provided",
                                    400)

            # Update existing fields
            if 'detections' in data:
                update_data['detect_data'] = data['detections']
            if 'catch_date' in data:
                update_data['catch_date'] = datetime.strptime(data['catch_date'], '%Y-%m-%d')
            if 'memo' in data:
                update_data['memo'] = data['memo']

            # Firebase 업데이트
            update_data['last_updated'] = datetime.now()
            fb_doc.update_catch(str(catch_id), update_data)

            # 업데이트된 데이터 가져오기
            updated_catch = fb_doc.get_catch(str(catch_id))

            # Firebase Storage 이미지 URLs 처리 (하위 호환성 유지)
            image_data = {}
            if updated_catch.get('images'):
                # 새로운 Firebase Storage 형식
                image_data = {
                    'imageUrl': updated_catch.get('images', {}).get('thumb_url'),  # 하위 호환성
                    'images': updated_catch.get('images')
                }
            elif updated_catch.get('photo_url'):
                # 기존 로컬 스토리지 형식
                image_data = {
                    'imageUrl': updated_catch.get('photo_url'),
                    'images': None
                }
            else:
                image_data = {
                    'imageUrl': None,
                    'images': None
                }

            update_catch_info = {
                                'id': catch_id,
                                'detections': updated_catch.get('detect_data'),
                                'catch_date': format_firebase_date(updated_catch.get('catch_date')),
                                'weight_kg': float(updated_catch['weight_kg']) if updated_catch.get('weight_kg') else None,
                                'length_cm': float(updated_catch['length_cm']) if updated_catch.get('length_cm') else None,
                                'latitude': float(updated_catch['latitude']) if updated_catch.get('latitude') else None,
                                'longitude': float(updated_catch['longitude']) if updated_catch.get('longitude') else None,
                                'memo': updated_catch.get('memo'),
                                **image_data
                            }
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    update_catch_info)

        except Exception as e:
            return error_response("요청 수행 중 오류가 발생하였습니다.",
                                  f'Internal Server Error :  {str(e)}',
                                  500)

    @app.route('/api/catches/<catch_id>', methods=['DELETE'])
    @token_required
    def delete_catch(user_id, catch_id):
        try:
            # Check if request-User exist
            current_user = fb_doc.get_user(user_id)
            if not current_user:
                return error_response("요청한 대상을 찾을 수 없습니다.",
                                      "Not Found : User",
                                      404)

            # Check if catch exists and belongs to user
            catch = fb_doc.get_catch(str(catch_id))
            user_ref = firebase_service.db.document(f'users/{user_id}')
            if not catch or catch.get('user_ref') != user_ref:
                return error_response("요청한 대상을 찾을 수 없습니다.",
                                      "Not Found : Catch",
                                      404)

            # Firebase에서 문서 삭제
            fb_doc.delete_catch(str(catch_id))
            return success_response("요청을 성공적으로 수행하였습니다.")

        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                "Internal Server Error",
                                500)


    @app.route('/api/predict/save', methods=['GET', 'POST'])
    @token_required
    def get_detections(user_id):
        imageUrl = request.args.get('imageUrl')
        if not imageUrl:
            return error_response("잘못된 요청입니다.",
                                  "Bad Request : imageURL is required",
                                  400)
        try:
            # Firebase에서 imageUrl로 잡은 물고기 조회 (새로운 Firebase Storage 형식 대응)
            catches = []

            # 먼저 새로운 형식으로 검색 (images.thumb_url 또는 images.origin_url)
            # 모든 catches 조회 - 추후 필요시 firebase_document.py에 함수 추가
            all_catches = firebase_service.query_collection('catches')
            for catch in all_catches:
                images = catch.get('images')
                if images and isinstance(images, dict):
                    # 새로운 형식: images 맵
                    if (images.get('thumb_url') == imageUrl or
                        images.get('origin_url') == imageUrl):
                        catches.append(catch)
                        break
                elif catch.get('photo_url') == imageUrl:
                    # 기존 형식: photo_url (하위 호환성)
                    catches.append(catch)
                    break

            if not catches:
                return error_response("잘못된 요청입니다.",
                                      "Not Found : catch result",
                                      404)

            catch = catches[0]

            # 응답 데이터 구성 (기존 호환성 유지)
            images = catch.get('images')
            if images and isinstance(images, dict):
                # 새로운 형식: 썸네일 URL 우선 반환
                image_url = images.get('thumb_url') or images.get('origin_url')
            else:
                # 기존 형식
                image_url = catch.get('photo_url')

            catch_result = {
                'detections': catch.get('detect_data'),
                'imageUrl': image_url,
                'images': images if isinstance(images, dict) else None
            }
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    catch_result)
        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                "Internal Server Error",
                                500)

    @app.route('/api/spots', methods=['GET'])
    def fishing_spot_all():
        try:
            # 메모리에서 낚시터 데이터 조회 (Firebase 대신)
            locations = []

            fishing_places_data = get_fishing_places_data()
            if fishing_places_data:
                for fishing_place_id, place in fishing_places_data.items():
                    location_data = {
                        'fishing_place_id': fishing_place_id,
                        'name': place.get('name'),
                        'type': place.get('type'),
                        'latitude': place.get('latitude'),
                        'longitude': place.get('longitude'),
                        'address_road': " ".join(place.get('address_road', '').split()[:3]) if place.get('address_road') else '',
                        'address_land': " ".join(place.get('address_land', '').split()[:3]) if place.get('address_land') else '',
                    }
                    locations.append(location_data)
            else:
                # 메모리 데이터가 없는 경우 Firebase 폴백
                fishing_place_docs = firebase_service.query_collection('fishing_places')
                for doc in fishing_place_docs:
                    doc_id = doc['id']
                    if doc_id.startswith('place_') and doc_id[6:].isdigit():
                        numeric_id = int(doc_id[6:])
                        location = doc.get('location')
                        if location and hasattr(location, 'latitude') and hasattr(location, 'longitude'):
                            latitude = location.latitude
                            longitude = location.longitude
                        else:
                            latitude = doc.get('latitude')
                            longitude = doc.get('longitude')

                        location_data = {
                            'fishing_place_id': numeric_id,
                            'name': doc.get('name'),
                            'type': doc.get('type'),
                            'latitude': latitude,
                            'longitude': longitude,
                            'address_road': " ".join(doc.get('address', {}).get('road', '').split()[:3]) if doc.get('address') else '',
                            'address_land': " ".join(doc.get('address', {}).get('land', '').split()[:3]) if doc.get('address') else '',
                        }
                        locations.append(location_data)

            locations = sorted(locations, key=custom_sort_key)

            return success_response("요청을 성공적으로 처리하였습니다",
                                    locations)

        except Exception as e:
            logging.error(f"Error getting fishing spots: {str(e)}")
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                'Internal Server Error',
                                500)
            
    @app.route('/api/spots/<int:spot_id>', methods=['GET'])
    def fishing_spot_by_id(spot_id):
        try:
            if not spot_id:
                return error_response("id 파라미터가 제공되지 않았습니다.",
                                      'Bad Request',
                                      400)

            # 메모리에서 낚시터 데이터 조회 (Firebase 대신)
            spot = None
            fishing_places_data = get_fishing_places_data()
            if fishing_places_data:
                spot = fishing_places_data.get(spot_id)
            else:
                # 메모리 데이터가 없는 경우 Firebase 폴백
                spot = firebase_service.get_document('fishing_places', f'place_{spot_id}')
                if not spot:
                    fishing_spots = firebase_service.query_collection('fishing_places', [('fishing_place_id', '==', spot_id)])
                    spot = fishing_spots[0] if fishing_spots else None

            if spot:
                # 메모리 데이터인 경우 이미 latitude, longitude가 직접 있음
                if fishing_places_data:
                    latitude = spot.get('latitude')
                    longitude = spot.get('longitude')
                else:
                    # Firebase GeoPoint 처리 (폴백 경우)
                    location_obj = spot.get('location')
                    if location_obj and hasattr(location_obj, 'latitude') and hasattr(location_obj, 'longitude'):
                        latitude = location_obj.latitude
                        longitude = location_obj.longitude
                    else:
                        latitude = spot.get('latitude')
                        longitude = spot.get('longitude')

                location = {
                    'fishing_place_id': spot.get('fishing_place_id'),
                    'name': spot.get('name'),
                    'type': spot.get('type'),
                    'latitude': latitude,
                    'longitude': longitude,
                    'address_road': spot.get('address', {}).get('road') if spot.get('address') else spot.get('address_road'),
                    'address_land': spot.get('address', {}).get('land') if spot.get('address') else spot.get('address_land'),
                    'phone_number': spot.get('phone_number'),
                    'main_fish_species': convert_list_to_string(spot.get('fish_species', []) if isinstance(spot.get('fish_species'), list) else spot.get('main_fish_species')),
                    'usage_fee': spot.get('usage_fee'),
                    'safety_facilities': convert_list_to_string(spot.get('facilities', {}).get('safety', []) if spot.get('facilities') else spot.get('safety_facilities')),
                    'convenience_facilities': convert_list_to_string(spot.get('facilities', {}).get('convenience', []) if spot.get('facilities') else spot.get('convenience_facilities')),
                }
                return success_response("요청을 성공적으로 처리하였습니다", 
                                        location)
            else:
                return error_response("해당 ID에 맞는 낚시터를 찾을 수 없습니다.",
                                      'Not Found',
                                      404)

        except Exception as e:
            logging.error(f"Error getting fishing spot {spot_id}: {str(e)}")
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                'Internal Server Error',
                                500)

        
    # Endpoint to handle avatar upload
    @app.route('/api/profile/avatar', methods=['POST'])
    @token_required
    def upload_avatar(user_id):
        # 파일 존재 여부 확인
        if 'avatar' not in request.files:
            return error_response("아바타 파일이 필요합니다.",
                                  "Bad Request",
                                  400)

        file = request.files['avatar']

        if file.filename == '':
            return error_response("파일이 선택되지 않았습니다.",
                                  "Bad Request",
                                  400)

        # 파일 크기 검증 (5MB 제한)
        MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)  # 포인터를 다시 처음으로

        if file_size > MAX_FILE_SIZE:
            return error_response("파일 크기가 5MB를 초과합니다.",
                                  "Request Entity Too Large",
                                  413)

        # 파일 형식 검증 (JPG, PNG만 허용)
        allowed_extensions = {'jpg', 'jpeg', 'png'}
        file_ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''

        if file_ext not in allowed_extensions:
            return error_response("JPG, PNG 형식만 업로드 가능합니다.",
                                  "Unsupported Media Type",
                                  415)

        try:
            # 이미지 파일 유효성 검증 (PIL로 실제 이미지 파일인지 확인)
            file_data = file.read()
            file.seek(0)  # 포인터 리셋

            # PIL로 이미지 파일 검증
            Image.open(io.BytesIO(file_data))

            # Firebase에서 현재 사용자 조회
            current_user = fb_doc.get_user(user_id)
            if not current_user:
                return error_response("사용자를 찾을 수 없습니다.",
                                    "Not Found",
                                    404)

            # 기존 아바타 버전 확인
            current_avatar = current_user.get('avatar')
            current_version = 0
            if current_avatar and isinstance(current_avatar, dict):
                current_version = current_avatar.get('version', 0)

            # Firebase Storage에 아바타 업로드
            avatar_data = firebase_service.upload_avatar_with_thumbnail(
                file_data, user_id, current_version
            )

            # 사용자 document 업데이트
            firebase_service.update_document('users', user_id, {'avatar': avatar_data})

            return success_response("아바타가 성공적으로 업로드되었습니다.",
                                  avatar_data)

        except Exception as e:
            print(f"Avatar upload error: {str(e)}")  # 디버깅용 로그
            return error_response("아바타 업로드 중 오류가 발생했습니다.",
                                  "Internal Server Error",
                                  500)
        
    # Haversine 공식으로 두 지점 간 거리 계산 (미터 단위)
    def calculate_distance(lat1, lon1, lat2, lon2):
        """두 지점 간의 거리를 미터 단위로 계산 (Haversine 공식)"""
        from math import radians, cos, sin, asin, sqrt

        R = 6371000  # 지구 반지름 (미터)
        lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])

        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))

        return R * c

    # 요청 지점 위치와 가장 가까운 관측소의 해양 날씨 API 호출
    @app.route('/api/weather/sea', methods=['POST'])
    def get_sea_weather_api():
        lat = request.form.get('lat')
        lon = request.form.get('lon')

        if lat is None or lon is None:
            return error_response('입력값이 잘못되었습니다.', 
                                  'Invalid input',
                                  400)

        lat = float(lat)
        lon = float(lon)

        ## 메모리에서 모든 관측소 가져온 후 Python에서 필터링 및 거리 계산 (1)
        try:
            # 메모리에서 모든 tidal_observations 가져오기 (Firebase 대신)
            tidal_observations_data = get_tidal_observations_data()
            if tidal_observations_data:
                all_observations = tidal_observations_data
            else:
                # 메모리 데이터가 없는 경우 Firebase 폴백
                all_observations = firebase_service.query_collection('tidal_observations')

            # 조건 1: 조위, 수온, 기온, 기압을 모두 관측하는 관측소 필터링
            filtered_obsrecent = []
            for obs in all_observations:
                obs_object = obs.get('obs_object', '')
                if ('조위' in obs_object and '수온' in obs_object and
                    '기온' in obs_object and '기압' in obs_object):

                    # 메모리 데이터인 경우 obs_lat, obs_lon 직접 사용
                    if tidal_observations_data:
                        obs_lat = obs.get('obs_lat')
                        obs_lon = obs.get('obs_lon')
                    else:
                        # Firebase GeoPoint 처리 (폴백 경우)
                        location_obj = obs.get('location')
                        if location_obj and hasattr(location_obj, 'latitude') and hasattr(location_obj, 'longitude'):
                            obs_lat = location_obj.latitude
                            obs_lon = location_obj.longitude
                        else:
                            obs_lat = obs.get('obs_lat')
                            obs_lon = obs.get('obs_lon')

                    # 위도/경도가 유효한 경우만 처리
                    if obs_lat is not None and obs_lon is not None:
                        distance = calculate_distance(lat, lon, float(obs_lat), float(obs_lon))
                        filtered_obsrecent.append({
                            'obs_station_id': obs.get('obs_station_id'),
                            'obs_post_id': obs.get('obs_post_id'),
                            'obs_post_name': obs.get('obs_post_name'),
                            'distance': distance
                        })

            # 거리순 정렬 후 가장 가까운 관측소 선택
            filtered_obsrecent.sort(key=lambda x: x['distance'])
            query_obsrecent = filtered_obsrecent[0] if filtered_obsrecent else None
        except Exception as e:
            logging.error(f"Error processing tidal observations: {str(e)}")
            query_obsrecent = None

        ## Firebase에서 모든 관측소 가져온 후 Python에서 필터링 및 거리 계산 (2)
        try:
            # 조건 2: 조수간만을 관측하고 '없음'이 포함되지 않은 관측소 필터링
            filtered_obspretab = []
            for obs in all_observations:
                obs_object = obs.get('obs_object', '')
                if '조수간만' in obs_object and '없음' not in obs_object:

                    # Firebase GeoPoint 처리
                    location_obj = obs.get('location')
                    if location_obj and hasattr(location_obj, 'latitude') and hasattr(location_obj, 'longitude'):
                        # GeoPoint 객체인 경우
                        obs_lat = location_obj.latitude
                        obs_lon = location_obj.longitude
                    else:
                        # 폴백: 기존 방식
                        obs_lat = obs.get('obs_lat')
                        obs_lon = obs.get('obs_lon')

                    # 위도/경도가 유효한 경우만 처리
                    if obs_lat is not None and obs_lon is not None:
                        distance = calculate_distance(lat, lon, float(obs_lat), float(obs_lon))
                        filtered_obspretab.append({
                            'obs_station_id': obs.get('obs_station_id'),
                            'obs_post_id': obs.get('obs_post_id'),
                            'obs_post_name': obs.get('obs_post_name'),
                            'distance': distance
                        })

            # 거리순 정렬 후 가장 가까운 관측소 선택
            filtered_obspretab.sort(key=lambda x: x['distance'])
            query_obspretab = filtered_obspretab[0] if filtered_obspretab else None
        except Exception as e:
            logging.error(f"Error processing tidal predictions: {str(e)}")
            query_obspretab = None
        
        # 선정된 데이터 기반 해양 관측소 API 호출    
        try:
            if query_obsrecent and query_obspretab:
                print(f"obs recent : {query_obsrecent}")
                print(f"obs pretab : {query_obspretab}")
                # 조위 관측 정보
                obsrecent_data = {
                    'obs_station_id': query_obsrecent['obs_station_id'],
                    'obs_post_id': query_obsrecent['obs_post_id'],
                    'obs_post_name': query_obsrecent['obs_post_name'],
                    'distance': query_obsrecent['distance'] / 1000
                }

                # 조수간만 관측소 정보
                obspretab_data = {
                    'obs_station_id': query_obspretab['obs_station_id'],
                    'obs_post_id': query_obspretab['obs_post_id'],
                    'obs_post_name': query_obspretab['obs_post_name'],
                    'distance': query_obspretab['distance'] / 1000
                }

                # KHOA API 호출
                try:
                    api_data = get_sea_weather_by_seapostid({
                        'obsrecent': obsrecent_data['obs_post_id'],
                        'obspretab': obspretab_data['obs_post_id']
                    })

                    # 프론트엔드 내 렌더링 데이터 구성
                    closest_data = {
                        'obsrecent': {
                            **obsrecent_data,
                            'api_response': api_data['obsrecent']
                        },
                        'obspretab': {
                            **obspretab_data,
                            'api_response': api_data['obspretab']
                        }
                    }
                    return success_response("요청이 성공적으로 처리되었습니다",
                                            closest_data)

                except Exception as e:
                    return error_response('API request failed',
                                          e,
                                          500)
            else:
                return error_response("잘못된 요청입니다.",
                                      'Bad Request', 
                                      400)
        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                'Internal Server Error', 
                                500)
            
    @app.route('/api/weather/land', methods=['POST'])
    def get_weather_api():
        try:
            lat = request.form.get('lat')
            lon = request.form.get('lon')
            
            if not lat or not lon:
                return error_response("잘못된 요청입니다.", 
                                    'Latitude and longitude are required', 
                                    400)
            try:
                lat = float(lat)
                lon = float(lon)
                
            except Exception as e:
                return error_response("잘못된 요청입니다",
                                    'Invalid coordinate format',
                                    400)
            # Get weather data
            weather_data = get_weather_by_coordinates(lat, lon)
            if not weather_data:
                return error_response('API 호출 진행 중 문제가 발생하였습니다.',
                                        'Internal Server Error',
                                        500)
                
            return success_response("요청을 성공적으로 처리하였습니다.", 
                                    weather_data)
            
        except Exception as e:
            return error_response("요청 진행 중 문제가 발생하였습니다.",
                                  "Internal Server Error",
                                  500)
                
    @app.route('/api/consent/check', methods=['GET'])
    @token_required
    def check_consent(user_id):
        try:
            # Firebase에서 AI 동의 정보 조회
            user_ref = firebase_service.db.document(f'users/{user_id}')
            consents = firebase_service.query_collection('ai_consents', [('user_ref', '==', user_ref)])
            consent = consents[0] if consents else None

            consent_result = {
                'hasConsent': bool(consent and consent.get('consent_given')),
                'lastConsentDate': consent.get('consent_date').isoformat() if consent and consent.get('consent_date') else None
            }
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    consent_result)
        except Exception as e:
            return error_response("요청 진행 중 오류가 발생하였습니다.",
                                "Internal Server Error",
                                500)

    @app.route('/api/consent', methods=['POST'])
    @token_required
    def update_consent(user_id):
        data = request.get_json()
        consent_given = data.get('consent', False)

        try:
            # Firebase에서 기존 AI 동의 정보 조회
            user_ref = firebase_service.db.document(f'users/{user_id}')
            consents = firebase_service.query_collection('ai_consents', [('user_ref', '==', user_ref)])
            consent = consents[0] if consents else None

            consent_data = {
                'user_ref': user_ref,
                'consent_given': consent_given,
                'consent_date': datetime.now()
            }

            if consent:
                # 기존 동의 정보 업데이트
                firebase_service.update_document('ai_consents', consent['id'], consent_data)
            else:
                # 새로운 동의 정보 생성
                firebase_service.create_document('ai_consents', consent_data)

            return success_response("요청이 성공적으로 수행되었습니다.")

        except Exception as e:
            return error_response("요청 수행 중 오류가 발생하였습니다.",
                                  "Internal Server Error",
                                  500)
            
    # 서비스 목록 API 추가
    @app.route('/api/services', methods=['GET'])
    def get_services():
        # 기본 서비스 목록 반환
        services = [
            {
                "id": 1,
                "name": "물때 정보",
                "icon": "/icons/tide.png",
                "route": "/spots"
            },
            {
                "id": 2,
                "name": "날씨 정보",
                "icon": "/icons/weather.png",
                "route": "/spots"
            },
            {
                "id": 3,
                "name": "내 기록",
                "icon": "/icons/record.png",
                "route": "/catches"
            },
            {
                "id": 4,
                "name": "커뮤니티",
                "icon": "/icons/community.png",
                "route": "/community"
            },
        ]
        return success_response("요청이 성공적으로 처리되었습니다.",
                                services)


    @app.route('/api/posts', methods=['GET'])
    @token_required
    def get_posts(user_id):
        try:
            page = request.args.get('page', 1, type=int)
            per_page = request.args.get('per_page', 10, type=int)

            # Firebase에서 모든 게시물 조회 (created_at 내림차순)
            posts = fb_doc.get_all_posts(order_by='-created_at')

            total = len(posts)
            offset = (page - 1) * per_page
            paginated_posts = posts[offset:offset + per_page]

            result = []
            for post in paginated_posts:
                # 임베딩된 사용자 정보 활용 (중복 조회 제거)
                if post.get('user_info'):
                    # 새로운 방식: 임베딩된 user_info 사용
                    embedded_user = post['user_info']
                    user = {
                        'username': embedded_user.get('username', 'Unknown'),
                        'avatar': embedded_user.get('avatar')
                    }
                else:
                    # 기존 방식: 사용자 조회 (하위 호환성)
                    if post.get('user_ref'):
                        user_id_from_ref = post['user_ref'].id
                        user = firebase_service.get_document('users', user_id_from_ref)
                    else:
                        user = firebase_service.get_document('users', post.get('user_id'))

                # 좋아요 조회 - username으로 직접 확인
                current_user = fb_doc.get_user(user_id)
                username = current_user.get('username') if current_user else user_id
                like_doc = firebase_service.db.collection('posts').document(post['id']).collection('likes').document(username).get()
                is_liked = like_doc.exists

                # 카운터 필드에서 직접 조회 (서브컬렉션 조회 제거)
                likes_count = post.get('likes_count', 0)
                comments_count = post.get('comments_count', 0)

                # 이미지 데이터 처리 (Firebase Storage 형식)
                images = post.get('images', [])
                image_urls = [img.get('thumb_url') for img in images if isinstance(img, dict) and img.get('thumb_url')]
                images_data = images

                post_data = {
                    'post_id': post['id'],
                    'user_id': post.get('user_id'),
                    'username': user.get('username') if user else 'Unknown',
                    'avatar': user.get('avatar') if user and user.get('avatar') else None,
                    'title': post.get('title'),
                    'content': post.get('content'),
                    'images': image_urls,  # 썸네일 URL 리스트 (호환성)
                    'images_data': images_data,  # 전체 이미지 데이터
                    'created_at': post.get('created_at').isoformat() if post.get('created_at') else None,
                    'likes_count': likes_count,
                    'comments_count': comments_count,
                    'is_liked': is_liked
                }
                result.append(post_data)

            total_pages = (total + per_page - 1) // per_page

            result_total = {
                'posts': result,
                'total': total,
                'pages': total_pages,
                'current_page': page
            }

            return success_response("요청이 성공적으로 처리되었습니다.",
                                    result_total)
        except Exception as e:
            logging.error(f"Error getting posts: {str(e)}")
            return error_response("게시물을 불러오는 중 오류가 발생했습니다.",
                                  "Internal Server Error",
                                  500)

    @app.route('/api/posts', methods=['POST'])
    @token_required
    def create_post(user_id):
        try:
            # Get form data
            title = request.form.get('title')
            content = request.form.get('content')
            images = request.files.getlist('images')

            if not title or not content:
                return error_response('제목과 내용은 필수입니다.',
                                      "Bad Request",
                                      400)

            # Handle image uploads with Firebase Storage
            uploaded_images = []
            for image in images:
                if image and allowed_file(image.filename):
                    try:
                        # 각 이미지별로 고유한 task_id 생성
                        task_id = firebase_service.generate_task_id()

                        # 이미지를 바이트로 변환
                        image_data = image.read()

                        # Firebase Storage에 원본/썸네일 업로드
                        image_urls = firebase_service.upload_images_with_thumbnail(
                            image_data, 'posts', task_id, image.filename
                        )

                        uploaded_images.append(image_urls)
                    except Exception as e:
                        logging.error(f"Error saving image {image.filename}: {str(e)}")
                        continue

            # Create new post data with user reference and embedded user info
            user_ref = firebase_service.db.document(f'users/{user_id}')

            # 사용자 정보 조회하여 임베딩
            user = firebase_service.get_document('users', user_id)
            user_info = {
                'user_id': user_id,
                'username': user.get('username') if user else 'Unknown'
            }

            post_data = schemas.create_post_schema(
                user_ref=user_ref,
                title=title,
                content=content,
                images=uploaded_images,
                user_info=user_info
            )

            # Firebase에 게시물 저장
            post_id = firebase_service.create_document('posts', post_data)

            # 작성자 정보 조회
            user = firebase_service.get_document('users', user_id)

            # 이미지 썸네일 URL 리스트 생성 (호환성을 위해)
            image_thumbnail_urls = [img.get('thumb_url') for img in uploaded_images if img.get('thumb_url')]

            response_data = {
                'message': '게시물이 성공적으로 작성되었습니다.',
                'post': {
                    'post_id': post_id,
                    'user_id': user_id,
                    'username': user.get('username') if user else None,
                    'avatar': user.get('avatar') if user and user.get('avatar') else None,
                    'title': title,
                    'content': content,
                    'images': image_thumbnail_urls,  # 호환성을 위해 썸네일 URL 리스트
                    'images_data': uploaded_images,  # 전체 이미지 데이터 (thumb_url, origin_url)
                    'created_at': post_data['created_at'].isoformat(),
                    'updated_at': post_data['updated_at'].isoformat(),
                    'likes_count': 0,
                    'comments_count': 0,
                    'is_liked': False
                }
            }
            return success_response("요청이 성공적으로 처리되었습니다.",
                                    response_data,
                                    201)

        except Exception as e:
            logging.error(f"Error creating post: {str(e)}")
            return error_response('게시물 작성 중 오류가 발생했습니다.',
                                  "Internal Server Error",
                                  500)

    @app.route('/api/posts/<post_id>', methods=['GET'])
    @token_required
    def get_post(user_id, post_id):
        try:
            # Firebase에서 게시물 조회
            post = firebase_service.get_document('posts', str(post_id))
            if not post:
                return error_response('게시물을 찾을 수 없습니다.',
                                      "Not Found : Post",
                                      404)

            # 작성자 정보 조회 - user_ref 또는 user_id 호환 처리
            if post.get('user_ref'):
                # 새로운 방식: user_ref 사용
                user_id_from_ref = post['user_ref'].id
                user = firebase_service.get_document('users', user_id_from_ref)
            else:
                # 기존 방식: user_id 사용 (하위 호환성)
                user = firebase_service.get_document('users', post.get('user_id'))
            if not user:
                return error_response('작성자를 찾을 수 없습니다.',
                                      "Not Found : User",
                                      404)

            # 좋아요 조회 - username으로 직접 확인
            current_user_for_like = firebase_service.get_document('users', user_id)
            username_for_like = current_user_for_like.get('username') if current_user_for_like else user_id
            like_doc = firebase_service.db.collection('posts').document(str(post_id)).collection('likes').document(username_for_like).get()
            is_liked = like_doc.exists

            # 카운터 필드에서 직접 조회 (서브컬렉션 조회 제거)
            likes_count = post.get('likes_count', 0)
            comments_count = post.get('comments_count', 0)

            # 이미지 데이터 처리 (Firebase Storage 형식)
            images_data = post.get('images', [])
            images = [img.get('thumb_url') for img in images_data if isinstance(img, dict) and img.get('thumb_url')]

            response_data = {
                'post_id': post['id'],
                'user_id': post.get('user_id'),
                'username': user.get('username'),
                'avatar': user.get('avatar') if user.get('avatar') else None,
                'title': post.get('title'),
                'content': post.get('content'),
                'images': images,
                'created_at': post.get('created_at').isoformat() if post.get('created_at') else None,
                'updated_at': post.get('updated_at').isoformat() if post.get('updated_at') else post.get('created_at').isoformat() if post.get('created_at') else None,
                'likes_count': likes_count,
                'comments_count': comments_count,
                'is_liked': is_liked
            }

            return success_response("요청을 성공적으로 수행하였습니다.",
                                    response_data)
        except Exception as e:
            logging.error(f"Error getting post {post_id}: {str(e)}")
            return error_response('게시물을 불러오는 중 오류가 발생했습니다.',
                                'Internal Server Error',
                                500)

    @app.route('/api/posts/<post_id>', methods=['PUT'])
    @token_required
    def update_post(user_id, post_id):
        try:
            # Firebase에서 게시물 조회 및 권한 확인
            post = firebase_service.get_document('posts', str(post_id))
            if not post or post.get('user_id') != user_id:
                return error_response('게시물을 찾을 수 없거나 수정 권한이 없습니다.',
                                      "Not Found",
                                      404)

            # 폼 데이터와 파일 가져오기
            data = request.form
            new_images = request.files.getlist('images')

            # Firebase Storage에 새 이미지 업로드
            uploaded_images = []
            for image in new_images:
                if image and allowed_file(image.filename):
                    try:
                        # 각 이미지별로 고유한 task_id 생성
                        task_id = firebase_service.generate_task_id()

                        # 이미지를 바이트로 변환
                        image_data = image.read()

                        # Firebase Storage에 원본/썸네일 업로드
                        image_urls = firebase_service.upload_images_with_thumbnail(
                            image_data, 'posts', task_id, image.filename
                        )

                        uploaded_images.append(image_urls)
                    except Exception as e:
                        logging.error(f"Error saving image {image.filename}: {str(e)}")
                        continue

            # 게시물 내용 업데이트
            update_data = {
                'title': data.get('title', post.get('title')),
                'content': data.get('content', post.get('content')),
                'images': uploaded_images,  # Firebase Storage 형식
                'updated_at': datetime.now()
            }

            # Firebase에 업데이트
            firebase_service.update_document('posts', str(post_id), update_data)

            # 이미지 썸네일 URL 리스트 생성 (호환성을 위해)
            image_thumbnail_urls = [img.get('thumb_url') for img in uploaded_images if img.get('thumb_url')]

            response_data = {
                'message': '게시물이 성공적으로 수정되었습니다.',
                'post': {
                    'post_id': str(post_id),
                    'title': update_data['title'],
                    'content': update_data['content'],
                    'images': image_thumbnail_urls,  # 썸네일 URL 리스트
                    'images_data': uploaded_images,  # 전체 이미지 데이터
                    'updated_at': update_data['updated_at'].isoformat(),
                }
            }
            return success_response("요청을 성공적으로 수행하였습니다",
                                    response_data)

        except Exception as e:
            logging.error(f"Error updating post {post_id}: {str(e)}")
            return error_response('게시물 수정 중 오류가 발생했습니다.',
                                  'Internal Server Error',
                                  500)

    @app.route('/api/posts/<post_id>', methods=['DELETE'])
    @token_required
    def delete_post(user_id, post_id):
        try:
            # Firebase에서 게시물 조회 및 권한 확인
            post = firebase_service.get_document('posts', str(post_id))
            if not post or post.get('user_id') != user_id:
                return error_response('게시물을 찾을 수 없거나 삭제 권한이 없습니다.',
                                      'Not Found',
                                      404)

            # 연결된 이미지 파일 삭제
            if post.get('images'):
                for image_url in post['images']:
                    image_path = os.path.join(current_app.config["UPLOAD_FOLDER"], os.path.basename(image_url))
                    if os.path.exists(image_path):
                        os.remove(image_path)

            # Firebase에서 게시물 삭제
            firebase_service.delete_document('posts', str(post_id))

            return success_response('게시물이 성공적으로 삭제되었습니다.')
        except Exception as e:
            logging.error(f"Error deleting post: {str(e)}")
            return error_response('게시물 삭제 중 오류가 발생했습니다.',
                                  'Internal Server Error',
                                  500)

    @app.route('/api/posts/<post_id>/like', methods=['POST', 'GET'])
    @token_required
    def toggle_like(user_id, post_id):
        try:
            # Firebase에서 게시물 존재 확인
            post = firebase_service.get_document('posts', str(post_id))
            if not post:
                return error_response('게시물을 찾을 수 없습니다.',
                                    'Not Found',
                                    404)

            # 사용자 정보 조회
            current_user = fb_doc.get_user(user_id)
            username = current_user.get('username') if current_user else user_id

            # 좋아요 토글
            result = fb_doc.toggle_like(str(post_id), username)

            if result['liked']:
                return success_response('좋아요가 추가되었습니다.',
                                        data={'is_liked': True,
                                              'likes_count': result['likes_count']})
            else:
                return success_response('좋아요가 취소되었습니다.',
                                        data={'is_liked': False,
                                              'likes_count': result['likes_count']})

        except Exception as e:
            logging.error(f"Error toggling like for post {post_id}: {str(e)}")
            return error_response('요청 진행 중 오류가 발생했습니다.',
                                  'Internal Server Error',
                                  500)

    @app.route('/api/posts/<post_id>/comments', methods=['GET'])
    @token_required
    def get_comments(user_id, post_id):
        try:
            # Firebase에서 게시물 존재 확인
            post = firebase_service.get_document('posts', str(post_id))
            if not post:
                return error_response('게시물을 찾을 수 없습니다.',
                                      'Not Found',
                                      404)

            # 댓글 서브컬렉션에서 댓글들 조회 (created_at 내림차순)
            comments = fb_doc.get_post_comments(str(post_id))

            # created_at으로 정렬 (Firebase에서 정렬이 아닌 경우 Python에서 정렬)
            comments.sort(key=lambda x: x.get('created_at', datetime.min), reverse=True)

            comments_data = []
            for comment in comments:
                # 댓글 작성자 정보 조회 - user_ref 또는 user_id 호환 처리
                if comment.get('user_ref'):
                    # 새로운 방식: user_ref 사용
                    user_id_from_ref = comment['user_ref'].id
                    user = firebase_service.get_document('users', user_id_from_ref)
                else:
                    # 기존 방식: user_id 사용 (하위 호환성)
                    user = firebase_service.get_document('users', comment.get('user_id'))
                if user:  # 사용자가 존재할 경우만 댓글 포함
                    # user_id 설정 - user_ref에서 추출하거나 기존 user_id 사용
                    if comment.get('user_ref'):
                        user_id_for_response = comment['user_ref'].id
                    else:
                        user_id_for_response = comment.get('user_id')

                    comments_data.append({
                        'comment_id': comment['id'],
                        'user_id': user_id_for_response,
                        'username': user.get('username'),
                        'avatar': user.get('avatar') if user.get('avatar') else None,
                        'content': comment.get('content'),
                        'created_at': comment.get('created_at').isoformat() if comment.get('created_at') else None,
                    })

            return success_response("요청을 성공적으로 수행하였습니다.",
                                    comments_data)

        except Exception as e:
            logging.error(f"Error getting comments for post {post_id}: {str(e)}")
            return error_response('댓글을 불러오는 중 오류가 발생했습니다.',
                                  'Internal Server Error',
                                  500)

    @app.route('/api/posts/<post_id>/comments', methods=['POST'])
    @token_required
    def create_comment(user_id, post_id):
        try:
            # Firebase에서 게시물 존재 확인
            post = firebase_service.get_document('posts', str(post_id))
            if not post:
                return error_response('댓글을 작성하고자 하는 게시물을 찾을 수 없습니다.',
                                      'Not Found',
                                      404)

            data = request.get_json()
            if not data or not data.get('content'):
                return error_response('댓글 내용을 작성해주세요.',
                                      'Bad Request',
                                      400)

            # 댓글 데이터 준비 with user reference and embedded user info
            user_ref = firebase_service.db.document(f'users/{user_id}')

            # 사용자 정보 조회하여 임베딩
            user = firebase_service.get_document('users', user_id)
            user_info = {
                'user_id': user_id,
                'username': user.get('username') if user else 'Unknown'
            }

            comment_data = schemas.create_comment_schema(
                user_ref=user_ref,
                content=data['content'],
                user_info=user_info
            )

            # Firebase 댓글 서브컬렉션에 댓글 추가
            comment_id = fb_doc.add_comment(str(post_id), comment_data)

            # 사용자 정보 조회
            user = firebase_service.get_document('users', user_id)

            response_comment_data = {
                'comment_id': comment_id,
                'user_id': user_id,
                'username': user.get('username') if user else None,
                'avatar': user.get('avatar') if user and user.get('avatar') else None,
                'content': comment_data['content'],
                'created_at': comment_data['created_at'].isoformat(),
            }

            return success_response('댓글이 성공적으로 작성되었습니다.',
                                    response_comment_data)

        except Exception as e:
            logging.error(f"Error creating comment for post {post_id}: {str(e)}")
            return error_response('댓글을 작성 중 오류가 발생했습니다.',
                                  'Internal Server Error',
                                  500)

    @app.route('/api/posts/top', methods=['GET'])
    def get_top_posts():
        try:
            # Firebase에서 모든 게시물 조회
            all_posts = fb_doc.get_all_posts()

            if not all_posts:
                return success_response("요청을 성공적으로 수행하였습니다", [])

            # 각 게시물에 대해 좋아요 수 계산 및 정렬
            posts_with_likes = []
            for post in all_posts:
                # 카운터 필드에서 직접 조회 (서브컬렉션 조회 제거)
                likes_count = post.get('likes_count', 0)
                posts_with_likes.append({
                    'post': post,
                    'likes_count': likes_count
                })

            # 좋아요 수와 생성일자 기준으로 정렬 (좋아요 내림차순, 생성일자 내림차순)
            posts_with_likes.sort(key=lambda x: (
                x['likes_count'],
                x['post'].get('created_at', datetime.min)
            ), reverse=True)

            # 상위 5개 게시물 선택
            top_posts = posts_with_likes[:5]

            result = []
            for item in top_posts:
                post = item['post']
                # 임베딩된 사용자 정보 활용 (중복 조회 제거)
                if post.get('user_info'):
                    # 새로운 방식: 임베딩된 user_info 사용
                    embedded_user = post['user_info']
                    user = {
                        'username': embedded_user.get('username', 'Unknown'),
                        'avatar': embedded_user.get('avatar')
                    }
                else:
                    # 기존 방식: 사용자 조회 (하위 호환성)
                    if post.get('user_ref'):
                        user_id_from_ref = post['user_ref'].id
                        user = firebase_service.get_document('users', user_id_from_ref)
                    else:
                        user = firebase_service.get_document('users', post.get('user_id'))
                # 카운터 필드에서 직접 조회 (서브컬렉션 조회 제거)
                comments_count = post.get('comments_count', 0)

                # 이미지 데이터 처리 (Firebase Storage 형식)
                images = post.get('images', [])
                image_urls = [img.get('thumb_url') for img in images if isinstance(img, dict) and img.get('thumb_url')]

                post_data = {
                    'post_id': post['id'],
                    'user_id': post.get('user_id'),
                    'username': user.get('username') if user else 'Unknown',
                    'title': post.get('title'),
                    'content': post.get('content'),
                    'images': image_urls,
                    'created_at': post.get('created_at').isoformat() if post.get('created_at') else None,
                    'likes_count': item['likes_count'],
                    'comments_count': comments_count,
                }
                result.append(post_data)

            return success_response("요청을 성공적으로 수행하였습니다",
                                    result)
        except Exception as e:
            logging.error(f"Error getting top posts: {str(e)}")
            return error_response('게시물 호출 중 오류가 발생하였습니다.',
                                  'Internal Server Error',
                                  500)
            
    # Flask 모든 응답에 대해 후처리 수행하도록 설정
    @app.after_request
    def add_header(response):
        """
        Cache setting for upload directory (1 year)
        """
        if request.path.startswith('/uploads/'):
            response.cache_control.max_age = 31536000  
            response.cache_control.public = True
        return response
        
    # SQLAlchemy Session teardown 제거됨 (Firebase 사용으로 비필요)