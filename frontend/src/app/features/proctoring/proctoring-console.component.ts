/* Proctoring review console: incident queue, human review, session report.

Ethical guardrails visible in the UI: incidents carry a seat label but no
student identity; the only decisions are Confirmer / Rejeter with a comment;
nothing sanctions or scores a student.
*/
import {
  Component,
  ElementRef,
  OnDestroy,
  OnInit,
  ViewChild,
  inject,
  signal,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ProctoringService } from '../../core/services/proctoring.service';
import { ExamsService } from '../../core/services/exams.service';
import { VideoService } from '../../core/services/video.service';
import { Exam } from '../../core/models/exam.model';
import { ProctoringIncident, SessionReport } from '../../core/models/proctoring.model';
import {
  RealtimeAlert,
  VideoAssetView,
  VideoEvidenceView,
  VideoSummary,
} from '../../core/models/video.model';

@Component({
  selector: 'app-proctoring-console',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Surveillance éthique</p>
          <h1 class="page-title">Console de surveillance</h1>
          <p class="page-subtitle">
            Le système observe et signale — il ne condamne jamais. Chaque incident porte une étiquette de place,
            jamais une identité d'étudiant. La décision reste humaine et tracée.
          </p>
          <p class="mt-2 inline-flex items-start gap-2 rounded-lg bg-purple-50 px-3 py-2 text-xs text-purple-800">
            <svg class="mt-0.5 h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75 11.25 15 15 9.75M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /></svg>
            <span>Indices non biométriques uniquement : seconde présence, silhouette attendue absente,
            inactivité prolongée, occlusion de place. Aucune reconnaissance faciale.</span>
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="proctoring-error">{{ error() }}</div>
      }

      <!-- Filters -->
      <div class="card flex flex-wrap items-end gap-4 p-5">
        <div>
          <label class="label">Statut</label>
          <select [value]="statusFilter()" (change)="onStatusFilter($any($event.target).value)" class="select">
            <option value="pending">En attente</option>
            <option value="confirmed">Confirmés</option>
            <option value="dismissed">Rejetés</option>
            <option value="">Tous</option>
          </select>
        </div>
        <div class="min-w-[14rem]">
          <label class="label">Examen</label>
          <select [value]="examFilter()" (change)="onExamFilter($any($event.target).value)" class="select">
            <option value="">Tous</option>
            @for (exam of exams(); track exam.id) {
              <option [value]="exam.id">{{ exam.title }}</option>
            }
          </select>
        </div>
        <span class="ml-auto badge-slate">{{ incidents().length }} incident(s) affiché(s)</span>
      </div>

      <!-- Incident queue -->
      <div class="table-wrap" data-testid="incident-queue">
        <div class="card-header">
          <h2 class="section-title">File d'incidents</h2>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Type</th>
                <th>Gravité</th>
                <th>Confiance</th>
                <th>Salle / place</th>
                <th>Examen</th>
                <th>Fragment</th>
                <th>Statut</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              @for (incident of incidents(); track incident.id) {
                <tr>
                  <td class="font-medium text-ink-800">{{ incident.type }}</td>
                  <td class="capitalize">{{ incident.severity }}</td>
                  <td>{{ incident.confidence !== null ? incident.confidence : '—' }}</td>
                  <td>{{ incident.room_code }} / {{ incident.seat_label }}</td>
                  <td>{{ incident.exam_title || '—' }}</td>
                  <td class="font-mono text-xs text-ink-400">{{ incident.clip_ref }}</td>
                  <td>
                    <span class="badge" [ngClass]="statusClass(incident.status)">{{ incident.status }}</span>
                  </td>
                  <td>
                    @if (incident.status === 'pending') {
                      <button (click)="selectIncident(incident)" class="link-action">Examiner</button>
                    } @else if (incident.decision_comment) {
                      <span class="text-xs text-ink-500">{{ incident.decision_comment }}</span>
                    }
                  </td>
                </tr>
              } @empty {
                <tr>
                  <td colspan="8">
                    <div class="empty-state border-0">
                      <p class="text-sm font-semibold text-ink-700">Aucun incident</p>
                      <p class="text-sm text-ink-500">Rien à examiner pour ce filtre.</p>
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </div>

      <!-- Review form for the selected incident -->
      @if (selected(); as incident) {
        <section class="card border-l-4 border-amber-400" data-testid="review-form">
          <div class="card-header">
            <h2 class="section-title">Examen de l'incident — {{ incident.type }}</h2>
            <span class="badge-amber">{{ incident.severity }}</span>
          </div>
          <div class="card-body">
            <div class="mb-4 grid grid-cols-1 gap-2 text-sm md:grid-cols-2">
              <p><strong class="text-ink-600">Salle / place :</strong> {{ incident.room_code }} / {{ incident.seat_label }}</p>
              <p><strong class="text-ink-600">Confiance :</strong> {{ incident.confidence }}</p>
              <p><strong class="text-ink-600">Gravité :</strong> {{ incident.severity }}</p>
              <p><strong class="text-ink-600">Fragment :</strong> {{ incident.clip_ref }}</p>
            </div>

            <p class="mb-4 text-sm text-ink-500">
              Le système ne produit aucun verdict automatique : confirmez ou rejetez cet indice
              avec un commentaire motivé.
            </p>

            <form [formGroup]="reviewForm" (ngSubmit)="submitReview()" class="space-y-3">
              <div>
                <label class="label">Décision (humaine)</label>
                <select formControlName="decision" class="select">
                  <option value="confirmed">Confirmer</option>
                  <option value="dismissed">Rejeter</option>
                </select>
              </div>
              <div>
                <label class="label">Commentaire motivé (obligatoire)</label>
                <textarea
                  formControlName="comment"
                  rows="2"
                  class="input resize-none"
                  placeholder="Ex. : deux silhouettes visibles sur le clip de référence."
                ></textarea>
              </div>
              @if (reviewError()) {
                <p class="text-sm text-red-600">{{ reviewError() }}</p>
              }
              <div class="flex gap-2">
                <button type="submit" [disabled]="reviewForm.invalid || reviewing()" class="btn-primary">
                  {{ reviewing() ? 'Enregistrement…' : 'Enregistrer la décision' }}
                </button>
                <button type="button" (click)="selected.set(null)" class="btn-ghost">Annuler</button>
              </div>
            </form>
          </div>
        </section>
      }

      <!-- Video intelligence (M4): upload, timeline, promotion -->
      <section class="card" data-testid="video-panel">
        <div class="card-header">
          <h2 class="section-title">Analyse vidéo d'examen (enregistrée)</h2>
          <span class="text-xs text-ink-400">indicateurs non biométriques — décision humaine requise</span>
        </div>
        <div class="card-body space-y-4">
          <div class="flex flex-wrap items-center gap-3">
            <div class="flex flex-col gap-1">
              <label class="label" for="session-picker">Session de surveillance</label>
              <select
                id="session-picker"
                data-testid="session-picker"
                class="input"
                [value]="selectedSessionId()"
                (change)="selectedSessionId.set($any($event.target).value)"
              >
                @for (s of sessions(); track s.id) {
                  <option [value]="s.id" [selected]="s.id === selectedSessionId()">
                    {{ s.source }} — {{ s.started_at | date: 'short' }}
                  </option>
                } @empty {
                  <option value="">Aucune session</option>
                }
              </select>
            </div>
            <input type="file" accept=".mp4,.avi,.mov,.mkv,.webm" (change)="onVideoSelected($event)" class="block w-full max-w-sm rounded-lg border border-ink-200 bg-white px-3 py-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-brand-700 hover:file:bg-brand-100" data-testid="video-upload-input" />
            <button (click)="uploadVideo()" [disabled]="!selectedFile() || uploading()" class="btn-primary btn-sm">
              {{ uploading() ? 'Analyse…' : 'Téléverser la vidéo' }}
            </button>
          </div>
          @if (videoError()) {
            <p class="text-sm text-red-600">{{ videoError() }}</p>
          }

          @if (videos().length) {
            <div class="flex flex-wrap gap-2">
              @for (video of videos(); track video.id) {
                <button (click)="selectVideo(video)" class="rounded-lg border px-3 py-1 text-xs font-medium transition" [ngClass]="selectedVideo()?.id === video.id ? 'border-brand-500 bg-brand-50 text-brand-700' : 'border-ink-200 text-ink-600 hover:border-brand-300'">
                  {{ video.created_at | date:'short' }} · {{ video.status }}
                </button>
              }
            </div>
          }

          @if (videoEvidence().length) {
            <div class="space-y-2" data-testid="evidence-timeline">
              @for (ev of videoEvidence(); track ev.id) {
                <div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-ink-200 p-3 text-sm">
                  <div>
                    <span class="font-semibold text-ink-800">{{ ev.timestamp_label }}</span>
                    <span class="ml-2 text-xs text-ink-500">{{ ev.detector }} · confiance {{ ev.confidence }}</span>
                  </div>
                  @if (ev.incident_id) {
                    <span class="badge-blue">incident créé</span>
                  } @else {
                    <button (click)="promote(ev)" class="link-action">Créer un incident (avis humain)</button>
                  }
                </div>
              }
            </div>
          }

          <div class="flex flex-wrap items-center gap-3 border-t border-ink-100 pt-4">
            <button (click)="loadSummary()" [disabled]="summaryLoading()" class="btn-primary btn-sm">
              {{ summaryLoading() ? 'Synthèse…' : 'Générer la synthèse IA' }}
            </button>
            <span class="text-xs text-ink-400">
              Le modèle reçoit uniquement les indices structurés — jamais les images ni une identité.
            </span>
          </div>
          @if (summaryError()) {
            <p class="text-sm text-red-600">{{ summaryError() }}</p>
          }
        </div>
      </section>

      <!-- AI summary of structured indicators -->
      @if (summary(); as s) {
        <section class="card border-l-4 border-brand-500" data-testid="ai-summary">
          <div class="card-header">
            <div>
              <h2 class="section-title">Synthèse IA des indices</h2>
              <p class="section-subtitle">{{ s.privacy }}</p>
            </div>
            <span
              class="badge"
              [ngClass]="s.risk_level === 'high' ? 'badge-red' : s.risk_level === 'medium' ? 'badge-amber' : 'badge-blue'"
            >
              risque {{ s.risk_level }}
            </span>
          </div>
          <div class="card-body space-y-4">
            <p class="text-sm text-ink-700">{{ s.summary }}</p>
            <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-4">
                <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Constats</h3>
                <ul class="space-y-1 text-sm text-ink-700">
                  @for (finding of s.key_findings; track finding.indicator) {
                    <li class="flex justify-between gap-3">
                      <span>{{ finding.indicator }}</span>
                      <span class="font-semibold">{{ finding.count }} · {{ finding.first_seen }}</span>
                    </li>
                  } @empty {
                    <li class="text-ink-500">Aucun indice sur cette portée.</li>
                  }
                </ul>
              </div>
              <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-4">
                <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Recommandations</h3>
                <ul class="list-disc space-y-1 pl-4 text-sm text-ink-700">
                  @for (recommendation of s.recommendations; track recommendation) {
                    <li>{{ recommendation }}</li>
                  }
                </ul>
              </div>
            </div>
            <p class="text-xs text-ink-400">
              {{ s.event_count }} indice(s) · fournisseur {{ s.provider }} · {{ s.generated_at | date:'short' }}
            </p>
          </div>
        </section>
      }

      <!-- Live camera monitoring -->
      <section class="card" data-testid="live-monitor">
        <div class="card-header">
          <div>
            <h2 class="section-title">Surveillance en direct (caméra locale)</h2>
            <p class="section-subtitle">
              Les captures sont analysées par le pipeline local à intervalle court. Aucune image n'est
              envoyée à un modèle de langage; chaque alerte reste un indice à revoir.
            </p>
          </div>
          <div class="flex gap-2">
            @if (!liveActive()) {
              <button (click)="startLiveMonitoring()" class="btn-primary btn-sm">Démarrer la caméra</button>
            } @else {
              <button (click)="stopLiveMonitoring()" class="btn-ghost btn-sm">Arrêter</button>
            }
          </div>
        </div>
        <div class="card-body space-y-3">
          @if (liveError()) {
            <div class="alert-error" data-testid="live-error">{{ liveError() }}</div>
          }
          <div class="overflow-hidden rounded-xl border border-ink-200 bg-ink-900">
            <video #liveVideo autoplay muted playsinline class="aspect-video w-full object-cover"></video>
            <canvas #liveCanvas class="hidden"></canvas>
          </div>
          <div class="flex flex-wrap items-center gap-3 text-xs text-ink-500">
            <span class="badge-blue">{{ liveActive() ? 'caméra active' : 'caméra inactive' }}</span>
            @if (liveBackend()) {
              <span>pipeline : {{ liveBackend() }}</span>
            }
            <span>{{ liveEvents().length }} indice(s) temps réel</span>
          </div>
          <div class="space-y-2" data-testid="live-alerts">
            @for (alert of liveAlerts(); track alert.id) {
              <div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-ink-200 p-3 text-sm">
                <div>
                  <span class="font-semibold text-ink-800">{{ alert.timestamp_label }}</span>
                  <span class="ml-2 text-xs text-ink-500">{{ alert.detector }} · confiance {{ alert.confidence }}</span>
                </div>
                <span class="badge-amber">à revoir</span>
              </div>
            } @empty {
              <p class="text-sm text-ink-500">Aucune alerte en direct pour le moment.</p>
            }
          </div>
        </div>
      </section>

      <!-- Session report -->
      @if (report(); as r) {
        <section class="card" data-testid="session-report">
          <div class="card-header">
            <div>
              <h2 class="section-title">Rapport de session — {{ r.exam_title }}</h2>
              <p class="section-subtitle">{{ r.privacy }}</p>
            </div>
          </div>
          <div class="card-body grid grid-cols-1 gap-4 md:grid-cols-3">
            <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-4">
              <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Par type d'indice</h3>
              <ul class="space-y-1 text-sm text-ink-700">
                @for (entry of entries(r.by_type); track entry[0]) {
                  <li class="flex justify-between"><span>{{ entry[0] }}</span><span class="font-semibold">{{ entry[1] }}</span></li>
                }
              </ul>
            </div>
            <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-4">
              <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Par salle</h3>
              <ul class="space-y-1 text-sm text-ink-700">
                @for (entry of entries(r.by_room); track entry[0]) {
                  <li class="flex justify-between"><span>{{ entry[0] }}</span><span class="font-semibold">{{ entry[1] }}</span></li>
                }
              </ul>
            </div>
            <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-4">
              <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Par statut</h3>
              <ul class="space-y-1 text-sm text-ink-700">
                @for (entry of entries(r.by_status); track entry[0]) {
                  <li class="flex justify-between"><span>{{ entry[0] }}</span><span class="font-semibold">{{ entry[1] }}</span></li>
                }
              </ul>
            </div>
          </div>
          <div class="border-t border-ink-100 px-5 py-3 text-sm text-ink-500 sm:px-6">
            {{ r.total_incidents }} incident(s) sur {{ r.sessions }} session(s) de surveillance.
          </div>
        </section>
      }
    </div>
  `,
})
export class ProctoringConsoleComponent implements OnInit, OnDestroy {
  private proctoringService = inject(ProctoringService);
  private examsService = inject(ExamsService);
  private videoService = inject(VideoService);
  private fb = inject(FormBuilder);

  @ViewChild('liveVideo') liveVideo?: ElementRef<HTMLVideoElement>;
  @ViewChild('liveCanvas') liveCanvas?: ElementRef<HTMLCanvasElement>;

  private cameraStream: MediaStream | null = null;
  private liveTimer: ReturnType<typeof setInterval> | null = null;
  private alertsSocket: WebSocket | null = null;
  private liveSessionId = '';

  readonly incidents = signal<ProctoringIncident[]>([]);
  readonly sessions = signal<any[]>([]);
  /** Session chosen in the picker; defaults to the first available. */
  readonly selectedSessionId = signal<string>('');

  currentSession(): { id: string } | null {
    const chosen = this.sessions().find((s) => s.id === this.selectedSessionId());
    return chosen ?? this.sessions()[0] ?? null;
  }
  readonly exams = signal<Exam[]>([]);
  readonly selected = signal<ProctoringIncident | null>(null);
  readonly report = signal<SessionReport | null>(null);
  readonly statusFilter = signal('pending');
  readonly examFilter = signal('');
  readonly loading = signal(false);
  readonly reviewing = signal(false);
  readonly error = signal('');
  readonly reviewError = signal('');
  // Video intelligence (M4)
  readonly videos = signal<VideoAssetView[]>([]);
  readonly videoEvidence = signal<VideoEvidenceView[]>([]);
  readonly selectedVideo = signal<VideoAssetView | null>(null);
  readonly uploading = signal(false);
  readonly videoError = signal('');
  readonly summary = signal<VideoSummary | null>(null);
  readonly summaryLoading = signal(false);
  readonly summaryError = signal('');
  readonly liveActive = signal(false);
  readonly liveError = signal('');
  readonly liveEvents = signal<VideoEvidenceView[]>([]);
  readonly liveAlerts = signal<VideoEvidenceView[]>([]);
  readonly liveBackend = signal('');

  reviewForm = this.fb.group({
    decision: 'confirmed',
    comment: '',
  });

  ngOnInit(): void {
    this.proctoringService.listSessions().subscribe({
      next: (sessions) => {
        this.sessions.set(sessions);
        if (!this.selectedSessionId() && sessions.length) {
          this.selectedSessionId.set(sessions[0].id);
        }
      },
    });
    this.examsService.listExams().subscribe({
      next: (exams) => this.exams.set(exams),
    });
    this.videoService.listVideos().subscribe({
      next: (body) => this.videos.set(body.assets),
    });
    this.loadIncidents();
    // Load the report for the first exam by default.
    this.examsService.listExams().subscribe({
      next: (exams) => {
        if (exams.length) {
          this.proctoringService.sessionReport(exams[0].id).subscribe({
            next: (r) => this.report.set(r),
          });
        }
      },
    });
  }

  loadIncidents(): void {
    this.loading.set(true);
    this.proctoringService
      .listIncidents({
        status: this.statusFilter() || undefined,
        exam_id: this.examFilter() || undefined,
      })
      .subscribe({
        next: (body) => {
          this.incidents.set(body.items);
          this.loading.set(false);
        },
        error: () => {
          this.error.set("Impossible de charger la file d'incidents.");
          this.loading.set(false);
        },
      });
  }

  onStatusFilter(value: string): void {
    this.statusFilter.set(value);
    this.loadIncidents();
  }

  onExamFilter(value: string): void {
    this.examFilter.set(value);
    this.loadIncidents();
    if (value) {
      this.proctoringService.sessionReport(value).subscribe({
        next: (r) => this.report.set(r),
      });
    }
  }

  selectIncident(incident: ProctoringIncident): void {
    this.selected.set(incident);
    this.reviewError.set('');
    this.reviewForm.reset({ decision: 'confirmed', comment: '' });
  }

  submitReview(): void {
    const incident = this.selected();
    if (!incident) return;
    const decision = this.reviewForm.value.decision as 'confirmed' | 'dismissed';
    const comment = (this.reviewForm.value.comment || '').trim();
    if (!comment) {
      this.reviewError.set('Un commentaire motivé est obligatoire.');
      return;
    }
    this.reviewing.set(true);
    this.proctoringService.review(incident.id, { decision, comment }).subscribe({
      next: () => {
        this.reviewing.set(false);
        this.selected.set(null);
        this.loadIncidents();
        if (this.examFilter()) {
          this.proctoringService
            .sessionReport(this.examFilter())
            .subscribe((r) => this.report.set(r));
        }
      },
      error: () => {
        this.reviewing.set(false);
        this.reviewError.set("L'enregistrement de la décision a échoué.");
      },
    });
  }

  entries(record: Record<string, number>): Array<[string, number]> {
    return Object.entries(record);
  }

  // ----- Video intelligence (M4) -----
  readonly selectedFile = signal<File | null>(null);

  onVideoSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile.set(input.files?.[0] ?? null);
  }

  uploadVideo(): void {
    const file = this.selectedFile();
    const session = this.currentSession();
    if (!file || !session) {
      this.videoError.set('Aucune session de surveillance disponible pour le dépôt.');
      return;
    }
    // Vercel serverless functions reject request bodies over 4.5 MB.
    const maxOnlineBytes = 4 * 1024 * 1024;
    if (file.size > maxOnlineBytes) {
      this.videoError.set('Vidéo trop volumineuse pour la version en ligne (4 Mo max). Compressez-la ou envoyez un extrait plus court.');
      return;
    }
    this.uploading.set(true);
    this.videoError.set('');
    this.videoService.upload(session.id, file).subscribe({
      next: (body) => {
        this.uploading.set(false);
        this.selectedFile.set(null);
        this.loadVideos();
        this.selectVideo({ id: body.id } as VideoAssetView);
      },
      error: (err) => {
        this.uploading.set(false);
        const code = err?.error?.error?.code;
        this.videoError.set(
          code === 'VIDEO_TYPE_NOT_ALLOWED' ? 'Format vidéo non autorisé.'
            : code === 'VIDEO_TOO_LARGE' || err?.status === 413 ? 'Vidéo trop volumineuse (4 Mo max en ligne).'
            : err?.status === 504 ? "L'analyse a pris trop de temps. Essayez une vidéo plus courte."
            : 'Le dépôt a échoué.'
        );
      },
    });
  }

  loadVideos(): void {
    this.videoService.listVideos().subscribe({
      next: (body) => {
        this.videos.set(body.assets);
        if (!this.selectedVideo() && body.assets.length) {
          this.selectVideo(body.assets[0]);
        }
      },
    });
  }

  selectVideo(video: VideoAssetView): void {
    this.selectedVideo.set(video);
    this.videoService.evidence(video.id).subscribe({
      next: (body) => this.videoEvidence.set(body.evidence),
    });
  }

  promote(ev: VideoEvidenceView): void {
    this.videoService.promote(ev.id).subscribe({
      next: () => this.loadIncidents(),
    });
  }

  loadSummary(): void {
    const video = this.selectedVideo();
    const session = this.currentSession();
    this.summaryLoading.set(true);
    this.summaryError.set('');
    const request = video
      ? this.videoService.summary(video.id)
      : session
        ? this.videoService.sessionSummary(session.id)
        : null;
    if (!request) {
      this.summaryLoading.set(false);
      this.summaryError.set('Aucune vidéo ou session disponible pour la synthèse.');
      return;
    }
    request.subscribe({
      next: (summary) => {
        this.summary.set(summary);
        this.summaryLoading.set(false);
      },
      error: () => {
        this.summaryLoading.set(false);
        this.summaryError.set('La synthèse IA est momentanément indisponible.');
      },
    });
  }

  async startLiveMonitoring(): Promise<void> {
    const session = this.currentSession();
    if (!session) {
      this.liveError.set('Aucune session de surveillance disponible.');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this.liveError.set('La caméra locale n’est pas disponible dans ce navigateur.');
      return;
    }
    try {
      this.liveSessionId = session.id;
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user' },
        audio: false,
      });
      this.cameraStream = stream;
      const element = this.liveVideo?.nativeElement;
      if (element) {
        element.srcObject = stream;
        await element.play().catch(() => undefined);
      }
      this.liveActive.set(true);
      this.liveError.set('');
      this.liveEvents.set([]);
      this.liveAlerts.set([]);
      this.connectAlerts(session.id);
      this.captureAndAnalyze(session.id);
      this.liveTimer = setInterval(
        () => this.captureAndAnalyze(session.id),
        4000
      );
    } catch {
      this.liveActive.set(false);
      this.liveError.set(
        'Accès à la caméra refusé ou indisponible. La surveillance enregistrée reste utilisable.'
      );
    }
  }

  stopLiveMonitoring(): void {
    if (this.liveTimer !== null) {
      clearInterval(this.liveTimer);
      this.liveTimer = null;
    }
    this.alertsSocket?.close();
    this.alertsSocket = null;
    this.cameraStream?.getTracks().forEach((track) => track.stop());
    this.cameraStream = null;
    const element = this.liveVideo?.nativeElement;
    if (element) element.srcObject = null;
    this.liveActive.set(false);
  }

  private connectAlerts(sessionId: string): void {
    this.alertsSocket?.close();
    // Exchange the auth header (added by the interceptor) for a one-time
    // ticket, so the JWT never appears in the WebSocket URL.
    this.videoService.requestAlertTicket().subscribe({
      next: ({ ticket }) => {
        const socket = new WebSocket(
          this.videoService.alertStreamUrl(ticket, sessionId)
        );
        socket.onmessage = (event) => {
          try {
            const alert = JSON.parse(event.data) as RealtimeAlert;
            if (alert.items?.length) {
              this.addLiveItems(alert.items);
            }
            if (alert.cv_backend) {
              this.liveBackend.set(alert.cv_backend);
            }
          } catch {
            // Ignore malformed realtime payloads.
          }
        };
        socket.onerror = () => undefined;
        this.alertsSocket = socket;
      },
      error: () => undefined,
    });
  }

  private captureAndAnalyze(sessionId: string): void {
    const video = this.liveVideo?.nativeElement;
    const canvas = this.liveCanvas?.nativeElement;
    if (!video || !canvas || video.readyState < 2) return;
    const width = video.videoWidth || 640;
    const height = video.videoHeight || 480;
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) return;
    context.drawImage(video, 0, 0, width, height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        this.videoService.analyzeFrame(sessionId, blob).subscribe({
          next: (response) => {
            this.liveBackend.set(response.cv_backend);
            if (response.events.length) {
              this.addLiveItems(response.events);
            }
          },
          error: () => {
            if (!this.liveEvents().length) {
              this.liveError.set('Analyse de la caméra indisponible pour le moment.');
            }
          },
        });
      },
      'image/jpeg',
      0.7
    );
  }

  private addLiveItems(items: VideoEvidenceView[]): void {
    const known = new Set(this.liveEvents().map((event) => event.id));
    const fresh = items.filter((event) => !known.has(event.id));
    if (!fresh.length) return;
    this.liveEvents.set([...fresh, ...this.liveEvents()].slice(0, 50));
    this.liveAlerts.set([...fresh, ...this.liveAlerts()].slice(0, 20));
  }

  ngOnDestroy(): void {
    this.stopLiveMonitoring();
  }

  statusClass(status: string): string {
    if (status === 'pending') return 'badge-amber';
    if (status === 'confirmed') return 'badge-blue';
    return 'badge-slate';
  }
}
