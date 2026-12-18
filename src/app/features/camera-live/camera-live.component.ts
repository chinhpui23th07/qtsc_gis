import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Input,
  OnChanges,
  OnDestroy,
  PLATFORM_ID,
  SimpleChanges,
  ViewChild,
  inject,
  signal,
} from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import {
  CameraLiveService,
  type ResolvedYoutubeCamera,
} from '@features/camera-live/services/camera-live.service';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-camera-live',
  standalone: true,
  templateUrl: './camera-live.component.html',
  styleUrl: './camera-live.component.scss',
})
export class CameraLiveComponent implements OnChanges, OnDestroy {
  @Input({ required: true }) cameraId = '';
  @Input() cameraName = '';
  // Keep existing inputs for compatibility with FeatureDetailsComponent.
  @Input() latitude: number | null = null;
  @Input() longitude: number | null = null;

  @ViewChild('playerBox') private playerBox?: ElementRef<HTMLDivElement>;
  private readonly service = inject(CameraLiveService);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly browser = isPlatformBrowser(inject(PLATFORM_ID));
  private destroyed = false;
  private reopenTimer: ReturnType<typeof setTimeout> | null = null;

  readonly feed = signal<ResolvedYoutubeCamera | null>(null);
  readonly message = signal('');
  readonly playing = signal(false);
  readonly useStandardYoutube = signal(false);
  readonly playerUrl = signal<SafeResourceUrl | null>(null);
  readonly playerPageLoaded = signal(false);

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['cameraId']) this.loadCamera();
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.clearTimer();
    this.playerUrl.set(null); // Unmount iframe to stop video.
  }

  loadCamera(): void {
    this.clearTimer();
    this.playing.set(false);
    this.playerUrl.set(null);
    this.playerPageLoaded.set(false);
    this.useStandardYoutube.set(false);
    this.message.set('');
    this.feed.set(null);
    if (!this.browser || !this.cameraId) return;
    try {
      this.feed.set(this.service.getSource(this.cameraId));
      // Camera selection auto-starts the muted video. No source dropdown.
      this.play();
    } catch (error) {
      this.message.set(error instanceof Error ? error.message : 'YouTube source not found.');
    }
  }

  play(): void {
    const source = this.feed();
    if (!this.browser || !source) return;
    this.clearTimer();
    this.playerPageLoaded.set(false);
    const url = this.service.getEmbedUrl(source.videoId, this.useStandardYoutube());
    this.playerUrl.set(this.sanitizer.bypassSecurityTrustResourceUrl(url));
    this.playing.set(true);
  }

  pause(): void {
    this.clearTimer();
    this.playing.set(false);
    this.playerUrl.set(null);
  }

  togglePlayback(): void {
    this.playing() ? this.pause() : this.play();
  }

  reload(): void {
    const previousId = this.cameraId;
    this.pause();
    this.reopenTimer = setTimeout(() => {
      this.reopenTimer = null;
      if (!this.destroyed && previousId === this.cameraId) this.play();
    }, 80);
  }

  switchDomain(): void {
    this.useStandardYoutube.update((value) => !value);
    this.reload();
  }

  private clearTimer(): void {
    if (this.reopenTimer !== null) clearTimeout(this.reopenTimer);
    this.reopenTimer = null;
  }

  onPlayerLoad(): void {
    // iframe load != video successfully playing.
    this.playerPageLoaded.set(true);
  }

  async fullscreen(): Promise<void> {
    const el = this.playerBox?.nativeElement;
    if (!el?.requestFullscreen) return;
    try {
      await el.requestFullscreen();
    } catch (error) {
      console.warn('[QTSC][YouTube] Fullscreen:', error);
    }
  }
}
