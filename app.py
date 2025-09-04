from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO, emit, join_room, leave_room
import os
import json
import base64
import zlib
import threading
import time
import random
import string
from datetime import datetime
import hashlib
import gc
from collections import deque
import traceback

app = Flask(__name__)
app.config['SECRET_KEY'] = 'rdp-railway-secret-key'
CORS(app, origins="*")

# Optimized SocketIO configuration for Railway.app
socketio = SocketIO(
    app, 
    cors_allowed_origins="*", 
    async_mode='eventlet',
    ping_timeout=90,  # More lenient for Railway
    ping_interval=30,  # Less frequent pings
    compression_threshold=512,
    max_http_buffer_size=2097152,  # 2MB for Railway's better resources
    engineio_logger=False,
    logger=False
)

# Data structures
connected_clients = {}
active_sessions = {}
token_to_session = {}
session_tokens = {}
disconnected_hosts = {}
frame_cache = {}
last_frame_hashes = {}

def generate_token():
    """Generate a unique 6-character token"""
    while True:
        token = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if token not in token_to_session:
            return token

@app.route('/')
def index():
    return "RDP Server Running on Railway.app", 200

@app.route('/health')
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'platform': 'railway',
        'clients': len(connected_clients),
        'sessions': len(active_sessions),
        'timestamp': datetime.now().isoformat()
    }), 200

@app.route('/stats')
def stats():
    """Statistics endpoint"""
    return jsonify({
        'connected_clients': len(connected_clients),
        'active_sessions': len(active_sessions),
        'tokens': list(token_to_session.keys()),
        'memory_usage': f"{len(str(frame_cache)) / 1024:.2f} KB"
    }), 200

@socketio.on('connect')
def on_connect():
    client_id = request.sid
    connected_clients[client_id] = {
        'id': client_id,
        'type': None,
        'connected_at': time.time(),
        'ip': request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr)
    }
    print(f"Client {client_id} connected from {connected_clients[client_id]['ip']}")
    emit('connection_established', {'client_id': client_id})

@socketio.on('disconnect')
def on_disconnect():
    client_id = request.sid
    
    try:
        if client_id in connected_clients:
            client = connected_clients[client_id]
            
            # Handle host disconnect
            if client.get('type') == 'host':
                session_id = client.get('session_id')
                if session_id and session_id in active_sessions:
                    token = session_tokens.get(session_id)
                    if token:
                        # Store disconnected host info for reconnection
                        disconnected_hosts[token] = {
                            'session_id': session_id,
                            'session_data': active_sessions[session_id].copy(),
                            'disconnect_time': time.time(),
                            'frame_cache': frame_cache.get(session_id),
                            'last_hash': last_frame_hashes.get(session_id)
                        }
                        print(f"Host {client_id} disconnected, token {token} preserved permanently")
                        
                        # Notify viewers
                        socketio.emit('host_temporarily_disconnected', {
                            'message': 'Host disconnected, waiting for reconnection...',
                            'token': token
                        }, room=session_id)
                    
                    # Clean up active session
                    del active_sessions[session_id]
                    
                    # Clear frame cache
                    if session_id in frame_cache:
                        del frame_cache[session_id]
                    if session_id in last_frame_hashes:
                        del last_frame_hashes[session_id]
            
            # Handle viewer disconnect
            elif client.get('type') == 'viewer':
                session_id = client.get('session_id')
                if session_id and session_id in active_sessions:
                    session = active_sessions[session_id]
                    if client_id in session.get('viewers', []):
                        session['viewers'].remove(client_id)
                        
                        # Notify host
                        host_id = session.get('host_id')
                        if host_id and host_id in connected_clients:
                            socketio.emit('viewer_disconnected', {
                                'viewer_count': len(session['viewers'])
                            }, room=host_id)
                    leave_room(session_id)
            
            print(f"Client {client_id} disconnected")
            del connected_clients[client_id]
    
    except Exception as e:
        print(f"Disconnect error: {str(e)}")
        traceback.print_exc()
    
    # Force garbage collection
    gc.collect()

@socketio.on('register_host')
def on_register_host(data):
    try:
        client_id = request.sid
        connected_clients[client_id]['type'] = 'host'
        connected_clients[client_id]['hostname'] = data.get('hostname', 'Unknown')
        connected_clients[client_id]['resolution'] = data.get('resolution', {'width': 1920, 'height': 1080})
        
        # Check for reconnection with existing token
        existing_token = None
        for token, host_info in disconnected_hosts.items():
            # Always restore previous session with same token
            existing_token = token
            session_id = host_info['session_id']
            
            # Restore session
            active_sessions[session_id] = host_info['session_data']
            active_sessions[session_id]['host_id'] = client_id
            
            # Restore frame cache if available
            if host_info.get('frame_cache'):
                frame_cache[session_id] = host_info['frame_cache']
            if host_info.get('last_hash'):
                last_frame_hashes[session_id] = host_info['last_hash']
            
            reconnect_time = int(time.time() - host_info['disconnect_time'])
            print(f"Host reconnected after {reconnect_time}s, restored token {token}")
            
            # Notify viewers of reconnection
            socketio.emit('host_reconnected', {
                'message': 'Host has reconnected!'
            }, room=session_id)
            break
        
        if not existing_token:
            # New host registration
            token = generate_token()
            session_id = f"host_{client_id}"
            
            active_sessions[session_id] = {
                'host_id': client_id,
                'viewers': [],
                'created_at': datetime.now().isoformat(),
                'hostname': data.get('hostname', 'Unknown'),
                'resolution': data.get('resolution')
            }
            
            token_to_session[token] = session_id
            session_tokens[session_id] = token
            print(f"New host registered with token {token}")
        else:
            token = existing_token
            # Remove from disconnected hosts
            del disconnected_hosts[token]
        
        connected_clients[client_id]['session_id'] = session_id
        join_room(session_id)
        
        # Initialize frame cache
        if session_id not in frame_cache:
            frame_cache[session_id] = {}
        
        emit('host_registered', {
            'session_id': session_id,
            'token': token,
            'reconnected': existing_token is not None
        })
        
        print(f"Host {client_id} registered with session {session_id} and token {token}")
    
    except Exception as e:
        print(f"Host registration error: {str(e)}")
        traceback.print_exc()
        emit('error', {'message': 'Failed to register host'})

@socketio.on('register_viewer')
def on_register_viewer(data):
    try:
        client_id = request.sid
        token = data.get('token', '').upper()
        
        if not token:
            emit('error', {'message': 'Token required'})
            return
        
        # Check both active and disconnected sessions
        session_id = token_to_session.get(token)
        
        # Check if host is temporarily disconnected
        if token in disconnected_hosts:
            emit('error', {'message': 'Host is temporarily offline. Please try again later.'})
            return
        
        if not session_id or session_id not in active_sessions:
            emit('error', {'message': 'Invalid or expired token'})
            return
        
        connected_clients[client_id]['type'] = 'viewer'
        connected_clients[client_id]['session_id'] = session_id
        
        session = active_sessions[session_id]
        if 'viewers' not in session:
            session['viewers'] = []
        session['viewers'].append(client_id)
        
        join_room(session_id)
        
        emit('viewer_registered', {
            'session_id': session_id,
            'hostname': session.get('hostname', 'Unknown'),
            'resolution': session.get('resolution')
        })
        
        # Notify host
        host_id = session.get('host_id')
        if host_id and host_id in connected_clients:
            socketio.emit('viewer_connected', {
                'viewer_count': len(session['viewers']),
                'viewer_id': client_id
            }, room=host_id)
        
        print(f"Viewer {client_id} joined session with token {token}")
    
    except Exception as e:
        print(f"Viewer registration error: {str(e)}")
        traceback.print_exc()
        emit('error', {'message': 'Failed to join session'})

@socketio.on('screen_data')
def on_screen_data(data):
    try:
        client_id = request.sid
        client = connected_clients.get(client_id)
        
        if not client or client.get('type') != 'host':
            return
        
        session_id = client.get('session_id')
        if not session_id or session_id not in active_sessions:
            return
        
        # Get image data
        image_data = data.get('image')
        if not image_data:
            return
        
        # Calculate hash for deduplication
        frame_hash = hashlib.md5(image_data.encode()).hexdigest()[:8]
        
        # Check if frame hasn't changed
        if session_id in last_frame_hashes and last_frame_hashes[session_id] == frame_hash:
            # Send no-change notification
            socketio.emit('screen_update', {
                'type': 'no_change',
                'hash': frame_hash
            }, room=session_id, skip_sid=client_id)
            return
        
        last_frame_hashes[session_id] = frame_hash
        
        # Try to compress the data
        compressed_data = None
        try:
            compressed = zlib.compress(image_data.encode(), level=1)
            if len(compressed) < len(image_data) * 0.85:  # Only use if 15% smaller
                compressed_data = base64.b64encode(compressed).decode()
        except:
            pass
        
        # Prepare update packet
        update_packet = {
            'width': data.get('width'),
            'height': data.get('height'),
            'timestamp': data.get('timestamp'),
            'hash': frame_hash
        }
        
        if compressed_data:
            update_packet['image'] = compressed_data
            update_packet['compressed'] = True
        else:
            update_packet['image'] = image_data
            update_packet['compressed'] = False
        
        # Send to viewers
        socketio.emit('screen_update', update_packet, room=session_id, skip_sid=client_id)
        
        # Cache the frame for late-joining viewers
        frame_cache[session_id] = update_packet
    
    except Exception as e:
        print(f"Screen data error: {str(e)}")

@socketio.on('request_last_frame')
def on_request_last_frame():
    """Send the last cached frame to a viewer who just joined"""
    try:
        client_id = request.sid
        client = connected_clients.get(client_id)
        
        if not client or client.get('type') != 'viewer':
            return
        
        session_id = client.get('session_id')
        if session_id and session_id in frame_cache:
            emit('screen_update', frame_cache[session_id])
    
    except Exception as e:
        print(f"Last frame request error: {str(e)}")

@socketio.on('mouse_event')
def on_mouse_event(data):
    try:
        client_id = request.sid
        client = connected_clients.get(client_id)
        
        if not client or client.get('type') != 'viewer':
            return
        
        session_id = client.get('session_id')
        if not session_id or session_id not in active_sessions:
            return
        
        session = active_sessions[session_id]
        host_id = session.get('host_id')
        
        if host_id and host_id in connected_clients:
            socketio.emit('execute_mouse', data, room=host_id)
    
    except Exception as e:
        print(f"Mouse event error: {str(e)}")

@socketio.on('keyboard_event')
def on_keyboard_event(data):
    try:
        client_id = request.sid
        client = connected_clients.get(client_id)
        
        if not client or client.get('type') != 'viewer':
            return
        
        session_id = client.get('session_id')
        if not session_id or session_id not in active_sessions:
            return
        
        session = active_sessions[session_id]
        host_id = session.get('host_id')
        
        if host_id and host_id in connected_clients:
            socketio.emit('execute_keyboard', data, room=host_id)
    
    except Exception as e:
        print(f"Keyboard event error: {str(e)}")

# Cleanup thread for old disconnected hosts
def cleanup_thread():
    while True:
        try:
            time.sleep(600)  # Check every 10 minutes
            current_time = time.time()
            
            # Clean up very old disconnected hosts (24 hours)
            old_hosts = []
            for token, host_info in disconnected_hosts.items():
                if current_time - host_info['disconnect_time'] > 86400:  # 24 hours
                    old_hosts.append(token)
            
            for token in old_hosts:
                hours = int((current_time - disconnected_hosts[token]['disconnect_time']) / 3600)
                print(f"Cleaning up old token: {token} (disconnected {hours}h ago)")
                
                session_id = disconnected_hosts[token]['session_id']
                
                # Clean up all references
                if token in token_to_session:
                    del token_to_session[token]
                if session_id in session_tokens:
                    del session_tokens[session_id]
                if session_id in frame_cache:
                    del frame_cache[session_id]
                if session_id in last_frame_hashes:
                    del last_frame_hashes[session_id]
                    
                del disconnected_hosts[token]
            
            # Force garbage collection
            if old_hosts:
                gc.collect()
                print(f"Cleaned up {len(old_hosts)} old sessions")
        
        except Exception as e:
            print(f"Cleanup error: {str(e)}")

# Start cleanup thread
cleanup = threading.Thread(target=cleanup_thread, daemon=True)
cleanup.start()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    print(f"Starting RDP server on port {port}")
    socketio.run(app, host='0.0.0.0', port=port)