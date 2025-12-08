"""
Test Voice Agent - Speech-to-Text and Text-to-Speech
"""
import asyncio
import base64
from pathlib import Path
from colorama import init, Fore

from backend.agents import VoiceAgent
from backend.services.openai_service import openai_manager

init(autoreset=True)


async def test_tts():
    """Test Text-to-Speech."""
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🔊 TEXT-TO-SPEECH TEST")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    voice_agent = VoiceAgent(openai_manager)
    
    # Test texts
    test_texts = [
        {
            "text": "Merhaba, hoş geldiniz! Size nasıl yardımcı olabilirim?",
            "voice": "nova",
            "speed": 1.0,
            "description": "Turkish greeting - Normal speed"
        },
        {
            "text": "Welcome to our hotel! How can I assist you today?",
            "voice": "alloy",
            "speed": 1.0,
            "description": "English greeting - Neutral voice"
        },
        {
            "text": "Restoranlarımız sabah saat 7'den gece 11'e kadar açıktır.",
            "voice": "nova",
            "speed": 0.9,
            "description": "Restaurant info - Slower for clarity"
        },
        {
            "text": "Havuz barında kokteyllerimiz ve alkolsüz içeceklerimiz mevcuttur.",
            "voice": "shimmer",
            "speed": 1.1,
            "description": "Bar info - Soft voice, bit faster"
        }
    ]
    
    for i, test in enumerate(test_texts, 1):
        print(f"{Fore.YELLOW}Test {i}/{len(test_texts)}: {test['description']}")
        print(f"{Fore.WHITE}Text: {test['text']}")
        print(f"{Fore.CYAN}Voice: {test['voice']}, Speed: {test['speed']}")
        
        try:
            result = await voice_agent.execute(
                operation="text_to_speech",
                text=test['text'],
                voice=test['voice'],
                speed=test['speed']
            )
            
            if result.get("error"):
                print(f"{Fore.RED}✗ Error: {result['error']}")
            else:
                audio_size = result.get("audio_size", 0)
                cost = result.get("cost", 0)
                
                print(f"{Fore.GREEN}✓ Audio generated!")
                print(f"{Fore.MAGENTA}Size: {audio_size:,} bytes ({audio_size/1024:.1f} KB)")
                print(f"{Fore.MAGENTA}Cost: ${cost:.6f}")
                print(f"{Fore.MAGENTA}Time: {result.get('execution_time', 0):.2f}s")
                
                # Save audio file
                audio_bytes = result.get("audio")
                if audio_bytes:
                    output_file = f"test_tts_{i}.mp3"
                    with open(output_file, "wb") as f:
                        f.write(audio_bytes)
                    print(f"{Fore.GREEN}💾 Saved: {output_file}")
        
        except Exception as e:
            print(f"{Fore.RED}✗ Exception: {str(e)}")
        
        print(f"{Fore.WHITE}{'-'*70}\n")
    
    print(f"{Fore.GREEN}🎉 TTS test completed!\n")


async def test_stt_simulated():
    """Test Speech-to-Text with simulated audio (requires actual audio file)."""
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🎤 SPEECH-TO-TEXT TEST (Simulated)")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    print(f"{Fore.YELLOW}⚠️  STT test requires actual audio file")
    print(f"{Fore.WHITE}To test STT:")
    print(f"{Fore.WHITE}1. Record audio (WebM, MP3, or WAV)")
    print(f"{Fore.WHITE}2. Save as 'test_audio.mp3'")
    print(f"{Fore.WHITE}3. Run this test again\n")
    
    # Check if test audio exists
    test_audio_path = Path("test_audio.mp3")
    
    if not test_audio_path.exists():
        print(f"{Fore.YELLOW}No test audio found. Skipping STT test.\n")
        return
    
    print(f"{Fore.GREEN}Found test audio file!")
    
    voice_agent = VoiceAgent(openai_manager)
    
    try:
        # Read audio file
        with open(test_audio_path, "rb") as f:
            audio_bytes = f.read()
        
        # Encode to base64
        audio_base64 = base64.b64encode(audio_bytes).decode('utf-8')
        
        print(f"{Fore.CYAN}Transcribing audio...")
        
        result = await voice_agent.execute(
            operation="speech_to_text",
            audio_data=audio_base64,
            language="tr"
        )
        
        if result.get("error"):
            print(f"{Fore.RED}✗ Error: {result['error']}")
        else:
            transcription = result.get("transcription", "")
            
            print(f"{Fore.GREEN}✓ Transcription successful!")
            print(f"\n{Fore.CYAN}Transcription:")
            print(f"{Fore.WHITE}{transcription}\n")
            print(f"{Fore.MAGENTA}Language: {result.get('language', 'N/A')}")
            print(f"{Fore.MAGENTA}Duration: {result.get('duration', 0):.1f}s")
            print(f"{Fore.MAGENTA}Cost: ${result.get('cost', 0):.6f}")
            print(f"{Fore.MAGENTA}Time: {result.get('execution_time', 0):.2f}s")
    
    except Exception as e:
        print(f"{Fore.RED}✗ Exception: {str(e)}")
    
    print(f"\n{Fore.WHITE}{'-'*70}\n")


async def test_voice_info():
    """Test voice agent information."""
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}ℹ️  VOICE AGENT INFORMATION")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    voice_agent = VoiceAgent(openai_manager)
    
    voices = voice_agent.get_available_voices()
    
    print(f"{Fore.YELLOW}Available Voices:")
    for voice_name, description in voices.items():
        is_default = "⭐" if voice_name == voice_agent.default_voice else "  "
        print(f"{Fore.WHITE}{is_default} {voice_name:10s} - {description}")
    
    print(f"\n{Fore.CYAN}Default Settings:")
    print(f"{Fore.WHITE}Voice: {voice_agent.default_voice}")
    print(f"{Fore.WHITE}Speed: {voice_agent.default_speed}x")
    
    print(f"\n{Fore.CYAN}Supported Languages:")
    print(f"{Fore.WHITE}Turkish (tr), English (en), German (de), French (fr),")
    print(f"{Fore.WHITE}Spanish (es), Italian (it), Russian (ru), Arabic (ar),")
    print(f"{Fore.WHITE}Chinese (zh), Japanese (ja), Korean (ko), and more...")
    
    print(f"\n{Fore.WHITE}{'-'*70}\n")


async def main():
    """Run all tests."""
    print(f"\n{Fore.CYAN}🏨 VOICE AGENT TEST SUITE")
    
    # Test 1: Voice info
    await test_voice_info()
    
    # Test 2: Text-to-Speech
    await test_tts()
    
    # Test 3: Speech-to-Text (if audio available)
    await test_stt_simulated()
    
    print(f"{Fore.GREEN}✅ All tests completed!\n")


if __name__ == "__main__":
    asyncio.run(main())
