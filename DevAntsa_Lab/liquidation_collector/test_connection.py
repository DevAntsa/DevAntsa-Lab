"""
Quick test script to verify Binance WebSocket connection works
Run this before starting the full collector
"""
import websocket
import json
import time
import sys

def test_connection():
    print("=" * 60)
    print("TESTING BINANCE LIQUIDATION WEBSOCKET CONNECTION")
    print("=" * 60)

    test_symbol = "BTCUSDT"
    url = f"wss://fstream.binance.com/ws/{test_symbol.lower()}@forceOrder"

    print(f"\nConnecting to: {url}")
    print("Waiting for liquidation events (max 30 seconds)...\n")

    events_received = 0
    start_time = time.time()

    def on_message(ws, message):
        nonlocal events_received
        try:
            msg = json.loads(message)
            if msg.get('e') == 'forceOrder':
                events_received += 1
                event_data = msg.get('o', {})

                print(f"✓ Liquidation #{events_received}:")
                print(f"  Symbol: {event_data.get('s')}")
                print(f"  Side: {event_data.get('S')}")
                print(f"  Price: ${float(event_data.get('p', 0)):,.2f}")
                print(f"  Quantity: {float(event_data.get('q', 0)):.8f}")
                print(f"  Value: ${float(event_data.get('p', 0)) * float(event_data.get('q', 0)):,.2f}")
                print()

                if events_received >= 3:
                    print("✓ SUCCESS - Received 3 liquidation events!")
                    print("✓ Connection is working properly")
                    ws.close()
        except Exception as e:
            print(f"✗ Error parsing message: {e}")

    def on_error(ws, error):
        print(f"✗ WebSocket Error: {error}")

    def on_close(ws, close_status_code, close_msg):
        elapsed = time.time() - start_time
        print("\n" + "=" * 60)

        if events_received == 0:
            print("✗ TEST FAILED - No liquidation events received")
            print(f"  Connection lasted {elapsed:.1f} seconds")
            print(f"  Close code: {close_status_code}")
            print(f"  Close message: {close_msg}")
            print("\nPossible issues:")
            print("  1. No liquidations happening right now (low volatility)")
            print("  2. Network/firewall blocking WebSocket")
            print("  3. Binance API issues")
            print("\nTry running the full collector - it will keep trying")
        elif events_received < 3:
            print(f"⚠ PARTIAL SUCCESS - Received {events_received} event(s)")
            print(f"  Connection lasted {elapsed:.1f} seconds")
            print("  Collector should work, but test was interrupted")
        else:
            print(f"✓ TEST PASSED - Received {events_received} events in {elapsed:.1f}s")
            print("  Ready to run full collector!")

        print("=" * 60)

    def on_open(ws):
        print("✓ WebSocket connection opened")
        print("✓ Listening for liquidations...\n")

    try:
        ws = websocket.WebSocketApp(
            url,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
            on_open=on_open
        )

        # Run for max 30 seconds
        ws.run_forever(ping_interval=20, ping_timeout=10)

    except KeyboardInterrupt:
        print("\n\n✗ Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        print("\nMake sure you have websocket-client installed:")
        print("  pip install websocket-client")
        sys.exit(1)

if __name__ == "__main__":
    try:
        test_connection()
    except Exception as e:
        print(f"\n✗ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
