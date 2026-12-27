import { useEffect, useRef, useState } from 'react';
import { Mic } from 'lucide-react';
import { toast } from './ui';

type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort?: () => void;
  onstart: (() => void) | null;
  onresult: ((event: any) => void) | null;
  onerror: ((event: any) => void) | null;
  onend: (() => void) | null;
};

function getRecognitionCtor(): (new () => SpeechRecognitionLike) | null {
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export default function VoiceButton({
  onTranscript,
  onInterim,
  onListeningChange,
  disabled = false,
  label = '语音搜索',
  className = '',
}: {
  onTranscript?: (text: string) => void;
  onInterim?: (text: string) => void;
  onListeningChange?: (listening: boolean) => void;
  disabled?: boolean;
  label?: string;
  className?: string;
}) {
  const [listening, setListening] = useState(false);
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  const stop = () => {
    try {
      recRef.current?.stop();
    } catch {
      /* ignore */
    }
    setListening(false);
    onListeningChange?.(false);
  };

  const start = () => {
    const Ctor = getRecognitionCtor();
    if (!Ctor) {
      toast('当前浏览器不支持语音识别，请使用 Chrome / Edge / Safari，或直接输入文字', 'error');
      return;
    }
    try {
      const rec = new Ctor();
      rec.lang = 'zh-CN';
      rec.interimResults = true;
      rec.continuous = false;
      rec.maxAlternatives = 1;
      let finalText = '';
      rec.onstart = () => {
        setListening(true);
        onListeningChange?.(true);
      };
      rec.onresult = (event: any) => {
        let interim = '';
        const results = event?.results || [];
        for (let i = event?.resultIndex || 0; i < results.length; i += 1) {
          const result = results[i];
          const text = result?.[0]?.transcript || '';
          if (result?.isFinal) finalText += text;
          else interim += text;
        }
        if (interim) onInterim?.(interim);
        if (finalText.trim()) onTranscript?.(finalText.trim());
      };
      rec.onerror = (event: any) => {
        const code = event?.error || '';
        const msg = code === 'not-allowed' || code === 'service-not-allowed'
          ? '麦克风权限被拒绝，请在浏览器地址栏允许麦克风后重试'
          : code === 'no-speech'
            ? '没有听到声音，请再试一次'
            : code === 'network'
              ? '语音识别网络不可用，请检查网络或直接输入文字'
              : '语音识别失败，请重试或直接输入文字';
        toast(msg, 'error');
      };
      rec.onend = () => {
        setListening(false);
        onListeningChange?.(false);
        recRef.current = null;
      };
      recRef.current = rec;
      rec.start();
    } catch {
      setListening(false);
      onListeningChange?.(false);
      toast('语音识别启动失败，请重试或直接输入文字', 'error');
    }
  };

  useEffect(() => () => {
    try {
      recRef.current?.abort?.();
    } catch {
      /* ignore */
    }
  }, []);

  return (
    <button
      type="button"
      className={`voice-btn ${listening ? 'listening' : ''} ${className}`}
      onClick={() => (listening ? stop() : start())}
      disabled={disabled}
      aria-label={listening ? '停止语音搜索' : label}
      title={listening ? '点击停止' : label}
      data-testid="voice-search-btn"
    >
      <Mic size={17} />
    </button>
  );
}
