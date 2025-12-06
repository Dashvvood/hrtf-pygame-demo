import pygame
import numpy as np
import sounddevice as sd
import math

# --- 配置参数 ---
SAMPLE_RATE = 44100  # 采样率
BUFFER_SIZE = 2048  # 音频缓冲区大小 (越小延迟越低，但太小可能爆音)

# 屏幕设置
SCREEN_WIDTH, SCREEN_HEIGHT = 800, 800
CENTER = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
MAX_RADIUS = 350     # 圆形空间的半径

# 声音参数范围
MIN_FREQ = 100.0     # 最远处的频率 (Hz)
MAX_FREQ = 1000.0    # 圆心的频率 (Hz)
BASE_AMPLITUDE = 0.5 # 基础音量

class AudioEngine:
    def __init__(self):
        self.phase = 0
        self.current_freq = 440.0
        self.current_pan = 0.0  # -1.0 (左) 到 1.0 (右)
        self.volume = 0.0       # 0.0 到 1.0
        
        # 启动音频流
        self.stream = sd.OutputStream(
            samplerate=SAMPLE_RATE,
            channels=2, # 立体声
            callback=self.audio_callback,
            blocksize=BUFFER_SIZE
        )
        self.stream.start()

    def update_params(self, distance, angle):
        """
        根据 GUI 传来的距离和角度更新音频参数
        """
        # 1. 计算频率：距离越近，频率越高
        # 将距离归一化 (0.0 到 1.0)
        norm_dist = min(distance / MAX_RADIUS, 1.0)
        # 线性插值 (距离 0 -> MAX_FREQ, 距离 MAX -> MIN_FREQ)
        target_freq = MAX_FREQ - (norm_dist * (MAX_FREQ - MIN_FREQ))
        self.current_freq = target_freq

        # 2. 计算方位 (Stereo Pan / ILD 近似 HRTF)
        # angle 是弧度。cos(angle) 对应 X 轴投影。
        # 如果音源在左边 (-X), cos < 0; 右边 (+X), cos > 0.
        self.current_pan = math.cos(angle) 

        # 3. 计算距离衰减 (可选：距离越远声音越小，符合物理规律，这里为了强调音调变化，保持适度音量)
        # 简单的线性衰减
        self.volume = BASE_AMPLITUDE * (1.0 - (norm_dist * 0.5))

    def audio_callback(self, outdata, frames, time, status):
        if status:
            print(status)
        
        # 生成时间数组
        t = (np.arange(frames) + self.phase) / SAMPLE_RATE
        t = t.reshape(-1, 1)
        
        # 生成正弦波 (可以根据需要改成方波或锯齿波以增加听感辨识度)
        # 使用正弦波比较柔和
        wave = np.sin(2 * np.pi * self.current_freq * t)
        
        # 处理立体声 (Binaural Panning)
        # 根据 pan 值计算左右声道增益
        # Pan: -1 (Left), 0 (Center), 1 (Right)
        # 使用 Constant Power Panning 算法
        pan_angle = (self.current_pan + 1) * (np.pi / 4) # 映射到 0 到 PI/2
        left_gain = np.cos(pan_angle)
        right_gain = np.sin(pan_angle)
        
        stereo_signal = np.zeros((frames, 2))
        stereo_signal[:, 0] = wave[:, 0] * left_gain * self.volume # 左声道
        stereo_signal[:, 1] = wave[:, 0] * right_gain * self.volume # 右声道
        
        outdata[:] = stereo_signal
        
        # 更新相位以防止波形断裂
        self.phase += frames
        self.phase %= SAMPLE_RATE

def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("声源定位模拟器 (HRTF/Doppler Effect Demo)")
    clock = pygame.time.Clock()

    # 初始化音频引擎
    audio = AudioEngine()

    running = True
    while running:
        # --- 1. 事件处理 ---
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # --- 2. 逻辑计算 ---
        mouse_x, mouse_y = pygame.mouse.get_pos()
        
        # 计算相对于圆心的向量
        dx = mouse_x - CENTER[0]
        dy = mouse_y - CENTER[1]
        
        distance = math.sqrt(dx**2 + dy**2)
        angle = math.atan2(dy, dx) # 获取弧度角

        # 限制距离在圆内（虽然声音可以超出，但在 GUI 上限制一下交互）
        if distance > MAX_RADIUS:
            # 如果鼠标在圆外，我们可以选择让声音停止，或者保持最远距离的声音
            # 这里我们让它保持最远距离的声音
            pass

        # 更新音频参数
        audio.update_params(distance, angle)

        # --- 3. 绘制 GUI ---
        screen.fill((20, 20, 30)) # 深色背景

        # 绘制主圆空间
        pygame.draw.circle(screen, (50, 50, 70), CENTER, MAX_RADIUS, 2)
        
        # 绘制圆心 (代表 "我")
        pygame.draw.circle(screen, (0, 255, 0), CENTER, 8) # 绿色代表听者
        font = pygame.font.SysFont(None, 24)
        text_me = font.render("Me (Listener)", True, (0, 255, 0))
        screen.blit(text_me, (CENTER[0] - 40, CENTER[1] - 30))

        # 绘制音源
        # 确保音源视觉上也在圆内（如果需要）
        source_color = (255, 50, 50) # 红色代表音源
        
        # 计算颜色的亮度随频率变化 (视觉反馈)
        intensity = int(255 * (1 - min(distance/MAX_RADIUS, 1)))
        dynamic_color = (255, intensity, intensity)
        
        pygame.draw.line(screen, (100, 100, 100), CENTER, (mouse_x, mouse_y), 1) # 连接线
        pygame.draw.circle(screen, dynamic_color, (mouse_x, mouse_y), 12)
        
        text_src = font.render(f"Freq: {int(audio.current_freq)}Hz", True, dynamic_color)
        screen.blit(text_src, (mouse_x + 15, mouse_y - 15))

        pygame.display.flip()
        clock.tick(60) # 60 FPS

    # 退出清理
    audio.stream.stop()
    audio.stream.close()
    pygame.quit()

if __name__ == "__main__":
    main()