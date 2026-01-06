from flask import Flask, request, jsonify, send_file
import io
import backtest_engine
import json

import glob
import os

app = Flask(__name__)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "service": "Backtest RPC Server"})

@app.route('/run_backtest', methods=['POST'])
def run_backtest():
    try:
        # 1. Parse Args
        data = request.json
        if not data:
            return jsonify({"error": "No JSON data provided"}), 400
            
        strategy_params = data.get('strategy', {})
        risk_params = data.get('risk', {})
        ignore_hours = data.get('ignore_hours', [])
        
        print(f"🚀 Received Backtest Request: {json.dumps(data, indent=2)}")
        
        # 2. Check Data
        data_path = os.path.abspath("data/historical")
        data_files = glob.glob(os.path.join(data_path, "*.csv"))
        print(f"📊 Data check: {len(data_files)} files in {data_path}")
        
        if not data_files:
            return jsonify({
                "error": f"Server has NO data in {data_path}. Please initialize data on VPS."
            }), 404
        
        # 3. Run Backtest
        engine = backtest_engine.BacktestEngine()
        
        # Check if data exists (optional, but good for logs)
        # engine.data_handler.load_all_local_data() 
        
        result = engine.precompute_replay(
            strategy_params,
            risk_params,
            ignore_hours=ignore_hours
        )
        
        if not result or not result.get('frames'):
            return jsonify({"error": "No frames generated. Strategy found no signals."}), 404
            
        # 4. Serialize
        print(f"✅ Generated {len(result['frames'])} frames. Serializing...")
        compressed_data = engine.save_replay_to_bytes(result)
        
        if not compressed_data:
            return jsonify({"error": "Serialization failed"}), 500
            
        # 4. Return File
        return send_file(
            io.BytesIO(compressed_data),
            mimetype='application/octet-stream',
            as_attachment=True,
            download_name='replay.pkl'
        )
        
    except Exception as e:
        print(f"❌ Error in run_backtest: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    # Run on 0.0.0.0:5000
    print("🚀 Starting Backtest RPC Server on port 5000...")
    app.run(host='0.0.0.0', port=5000)
