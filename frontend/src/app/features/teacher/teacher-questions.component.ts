import { Component, inject, signal, computed } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { environment } from '../../../environments/environment';

interface Question {
  id: string;
  question_text: string;
  question_type: string;
  difficulty: string;
  bloom_level: string | null;
  topic: string | null;
  explanation: string;
  options: { label: string; text: string; is_correct: boolean }[] | null;
  correct_answer: string;
  source_type: string;
  source_question_id: string | null;
  status: string;
  validation_report: { severity: string; validator: string; message: string }[];
  generation_meta: any;
  confidence_score: number | null;
  created_at: string;
}

interface Exam {
  id: string;
  title: string;
  status: string;
  starts_at: string;
  course_id: string | null;
  duration_min: number;
  variant_of_exam_id?: string | null;
}

@Component({
  selector: 'app-teacher-questions',
  standalone: true,
  imports: [FormsModule],
  template: `
    <div class="page-wrap">
      <header class="page-header">
        <div>
          <h1 class="text-2xl font-bold">Banque de questions</h1>
          <p class="page-subtitle">Génération depuis les documents du cours, relecture et variantes — moteur récupéré de l'open source (socratic_ai_backend + opentest)</p>
        </div>
        <span class="badge badge-purple">M4</span>
      </header>

      <!-- Génération -->
      <section class="card card-pad mb-6">
        <h2 class="card-header">Générer des questions depuis le corpus du cours</h2>
        <div class="grid gap-3 md:grid-cols-6 mt-3">
          <div class="md:col-span-2">
            <label class="label" for="gen-course">Cours</label>
            <select id="gen-course" class="select" [(ngModel)]="gen.courseId" (change)="loadBank(); loadExams()">
              @for (c of courses(); track c.id) {
                <option [value]="c.id">{{ c.code }} — {{ c.title }}</option>
              }
            </select>
          </div>
          <div>
            <label class="label" for="gen-count">Nombre</label>
            <input id="gen-count" type="number" min="1" max="20" class="input" [(ngModel)]="gen.count" />
          </div>
          <div>
            <label class="label" for="gen-diff">Difficulté</label>
            <select id="gen-diff" class="select" [(ngModel)]="gen.difficulty">
              <option value="mixed">Mixte</option><option value="easy">Facile</option>
              <option value="medium">Moyen</option><option value="hard">Difficile</option>
            </select>
          </div>
          <div>
            <label class="label" for="gen-type">Type</label>
            <select id="gen-type" class="select" [(ngModel)]="gen.type">
              <option value="mcq">QCM</option><option value="open_ended">Ouvert</option>
              <option value="both">Mixte</option>
            </select>
          </div>
          <div>
            <label class="label" for="gen-bloom">Bloom</label>
            <select id="gen-bloom" class="select" [(ngModel)]="gen.bloom">
              <option [value]="''">—</option>
              <option value="remember">Mémoriser</option><option value="understand">Comprendre</option>
              <option value="apply">Appliquer</option><option value="analyze">Analyser</option>
              <option value="evaluate">Évaluer</option><option value="create">Créer</option>
            </select>
          </div>
        </div>
        <div class="mt-4 flex items-center gap-3">
          <button class="btn btn-primary" (click)="generate()" [disabled]="generating()">
            {{ generating() ? 'Génération…' : 'Générer (brouillons)' }}
          </button>
          @if (genMeta()) {
            <span class="badge" [class]="genMeta().fallback ? 'badge-amber' : 'badge-green'">
              {{ genMeta().fallback ? 'Fallback déterministe (hors ligne)' : 'Modèle IA (' + genMeta().provider + ')' }}
            </span>
          }
        </div>
      </section>

      <!-- Filtres + banque -->
      <section class="card card-pad mb-6">
        <div class="flex flex-wrap items-end gap-3">
          <div>
            <label class="label" for="f-status">Statut</label>
            <select id="f-status" class="select" [(ngModel)]="filters.status" (change)="loadBank()">
              <option value="">Tous</option><option value="draft">Brouillon</option>
              <option value="approved">Approuvé</option><option value="rejected">Rejeté</option>
            </select>
          </div>
          <div>
            <label class="label" for="f-diff">Difficulté</label>
            <select id="f-diff" class="select" [(ngModel)]="filters.difficulty" (change)="loadBank()">
              <option value="">Toutes</option><option value="easy">Facile</option>
              <option value="medium">Moyen</option><option value="hard">Difficile</option>
            </select>
          </div>
          <span class="text-sm text-slate-500 ml-auto">{{ bank().length }} question(s)</span>
        </div>

        @if (loadingBank()) {
          <div class="skeleton h-16 mt-4"></div>
        } @else if (bank().length === 0) {
          <div class="empty-state">Aucune question — générez-en depuis le corpus du cours ci-dessus.</div>
        } @else {
          <div class="table-wrap mt-4">
            <table class="data-table">
              <thead><tr>
                <th>Question</th><th>Type</th><th>Diff. / Bloom</th><th>Source</th><th>Statut</th><th>Actions</th>
              </tr></thead>
              <tbody>
                @for (q of bank(); track q.id) {
                  <tr>
                    <td class="max-w-md">
                      <div class="font-medium">{{ q.question_text }}</div>
                      @if (q.validation_report; as vr) {
                        <div class="mt-1 flex flex-wrap gap-1">
                          @for (i of vr.slice(0, 2); track i.validator + i.message) {
                            <span class="badge" [class]="i.severity === 'error' ? 'badge-red' : 'badge-amber'" [title]="i.message">
                              {{ i.validator }}
                            </span>
                          }
                        </div>
                      }
                    </td>
                    <td>{{ q.question_type === 'mcq' ? 'QCM' : 'Ouvert' }}</td>
                    <td>{{ q.difficulty }}{{ q.bloom_level ? ' / ' + q.bloom_level : '' }}</td>
                    <td>
                      <span class="badge" [class]="q.source_type === 'similarity' ? 'badge-purple' : 'badge-blue'">
                        {{ q.source_type === 'similarity' ? 'Variante' : q.source_type === 'manual' ? 'Manuelle' : 'Document' }}
                      </span>
                    </td>
                    <td>
                      <span class="badge" [class]="q.status === 'approved' ? 'badge-green' : q.status === 'rejected' ? 'badge-red' : 'badge-slate'">{{ q.status }}</span>
                    </td>
                    <td>
                      <div class="flex flex-wrap gap-1">
                        @if (q.status === 'draft') {
                          <button class="btn btn-success btn-xs" (click)="review(q, 'approved')">Approuver</button>
                          <button class="btn btn-danger btn-xs" (click)="review(q, 'rejected')">Rejeter</button>
                        }
                        <button class="btn btn-secondary btn-xs" (click)="openRefine(q)">Affiner</button>
                        <button class="btn btn-secondary btn-xs" (click)="makeSimilar(q)">Variante</button>
                        <button class="btn btn-ghost btn-xs" (click)="archive(q)">Archiver</button>
                      </div>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </section>

      <!-- Affinage -->
      @if (refining()) {
        <section class="card card-pad mb-6">
          <h2 class="card-header">Affiner la question (flux de raffinement récupéré)</h2>
          <p class="text-sm text-slate-600 mt-2">{{ refining()?.question_text }}</p>
          <div class="mt-3 flex gap-2">
            <input class="input flex-1" placeholder="Instruction naturelle : « rendre la question plus difficile »" [(ngModel)]="refineInstruction" />
            <button class="btn btn-primary" (click)="submitRefine()" [disabled]="refineBusy()">Appliquer</button>
            <button class="btn btn-ghost" (click)="refining.set(null)">Annuler</button>
          </div>
        </section>
      }

      <!-- Constructeur d'examen -->
      <section class="card card-pad mb-6">
        <h2 class="card-header">Constructeur d'examen</h2>
        <div class="flex flex-wrap items-end gap-3 mt-3">
          <div class="min-w-64">
            <label class="label" for="exam-select">Examen</label>
            <select id="exam-select" class="select" [(ngModel)]="selectedExamId" (change)="loadExamQuestions()">
              @for (e of exams(); track e.id) {
                <option [value]="e.id">{{ e.title }} ({{ e.status }}){{ e.variant_of_exam_id ? ' — variante' : '' }}</option>
              }
            </select>
          </div>
          <button class="btn btn-secondary" (click)="loadExams()" [disabled]="!gen.courseId">Rafraîchir</button>
          @if (selectedExamId()) {
            <button class="btn btn-primary" (click)="generateSimilarExam()">Générer un examen similaire</button>
            <button class="btn btn-success" (click)="publishExam()" [disabled]="publishing()">Publier</button>
          }
        </div>

        @if (variantSourceTitle(); as srcTitle) {
          <p class="mt-3 text-sm text-ink-500" data-testid="variant-source">
            <span class="badge-purple">variante</span>
            Générée à partir de l'examen : « {{ srcTitle }} »
          </p>
        }

        @if (examQuestions().length) {
          <div class="table-wrap mt-4">
            <table class="data-table">
              <thead><tr><th>#</th><th>Question</th><th>Pts</th><th>Réponse</th></tr></thead>
              <tbody>
                @for (item of examQuestions(); track item.question.id) {
                  <tr>
                    <td>{{ item.position + 1 }}</td>
                    <td>{{ item.question.question_text }}</td>
                    <td>{{ item.points }}</td>
                    <td>{{ item.question.correct_answer }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else if (selectedExamId()) {
          <div class="empty-state">Aucune question attachée — attachez des questions approuvées ou générez un examen similaire (utilise l'archive d'examens passés).</div>
        }

        @if (approvedForAttach().length && selectedExamId()) {
          <div class="mt-4">
            <p class="label">Attacher une question approuvée :</p>
            <div class="flex flex-wrap gap-1">
              @for (q of approvedForAttach(); track q.id) {
                <button class="btn btn-ghost btn-xs" (click)="attach(q)">{{ q.question_text.slice(0, 60) }}…</button>
              }
            </div>
          </div>
        }
      </section>

      @if (similarResult()) {
        <section class="card card-pad mb-6">
          <h2 class="card-header">Examen similaire généré</h2>
          <p class="text-sm mt-2">
            Source : {{ similarResult().structure_profile.source_origin === 'past_exam' ? 'archive d\u2019examens passés' : 'questions attachées' }} ·
            {{ similarResult().structure_profile.question_count }} question(s) · types : {{ typeSummary() }}
          </p>
          <div class="table-wrap mt-3">
            <table class="data-table">
              <thead><tr><th>Question d'origine</th><th>Variante générée</th><th>Similitude</th></tr></thead>
              <tbody>
                @for (m of similarResult().mappings; track m.variant_question_id) {
                  <tr>
                    <td class="max-w-xs">{{ m.source_question_text }}</td>
                    <td class="max-w-xs">{{ m.variant_question_text }}</td>
                    <td><span class="badge" [class]="m.similarity < 0.8 ? 'badge-green' : 'badge-red'">{{ m.similarity }}</span></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <p class="text-sm text-slate-500 mt-3">La variante est un <strong>brouillon</strong> : relecture enseignante obligatoire avant publication.</p>
        </section>
      }

      @if (message(); as m) {
        <div class="card card-pad mt-4" [class]="m.kind === 'error' ? 'border-red-300' : 'border-green-300'">
          {{ m.text }}
        </div>
      }
    </div>
  `,
})
export class TeacherQuestionsComponent {
  private http = inject(HttpClient);
  private base = environment.apiUrl;

  courses = signal<any[]>([]);
  bank = signal<Question[]>([]);
  exams = signal<Exam[]>([]);
  examQuestions = signal<any[]>([]);
  loadingBank = signal(false);
  generating = signal(false);
  refineBusy = signal(false);
  publishing = signal(false);
  selectedExamId = signal('');
  genMeta = signal<any>(null);
  similarResult = signal<any>(null);
  message = signal<{ kind: string; text: string } | null>(null);
  refineInstruction = '';
  refining = signal<Question | null>(null);

  gen = { courseId: '', count: 5, difficulty: 'mixed', type: 'both', bloom: '' };
  filters = { status: '', difficulty: '' };

  approvedForAttach = computed(() =>
    this.bank().filter(q => q.status === 'approved')
  );

  /** The currently selected exam, when loaded. */
  selectedExam = computed(() =>
    this.exams().find(e => e.id === this.selectedExamId()) ?? null
  );

  /** Title of the source examination when the selected exam is a variant. */
  variantSourceTitle = computed(() => {
    const exam = this.selectedExam();
    if (!exam?.variant_of_exam_id) return null;
    const source = this.exams().find(e => e.id === exam.variant_of_exam_id);
    return source ? source.title : null;
  });

  typeSummary(): string {
    const d = this.similarResult()?.structure_profile?.type_distribution ?? {};
    return Object.entries(d).map(([k, v]) => `${k}: ${v}`).join(', ');
  }

  ngOnInit() {
    this.http.get<any[]>(`${this.base}/learning/courses`).subscribe({
      next: (courses) => {
        this.courses.set(courses);
        if (courses.length) {
          this.gen.courseId = courses[0].id;
          this.loadBank();
          this.loadExams();
        }
      },
    });
  }

  notify(kind: string, text: string) {
    this.message.set({ kind, text });
    setTimeout(() => this.message.set(null), 6000);
  }

  loadBank() {
    if (!this.gen.courseId) return;
    this.loadingBank.set(true);
    const params = new URLSearchParams({ course_id: this.gen.courseId, limit: '100' });
    if (this.filters.status) params.set('status_filter', this.filters.status);
    if (this.filters.difficulty) params.set('difficulty', this.filters.difficulty);
    this.http.get<{ items: Question[] }>(`${this.base}/questions?${params}`).subscribe({
      next: (r) => { this.bank.set(r.items); this.loadingBank.set(false); },
      error: () => this.loadingBank.set(false),
    });
  }

  loadExams() {
    if (!this.gen.courseId) return;
    this.http.get<Exam[]>(`${this.base}/exams?course_id=${this.gen.courseId}`).subscribe({
      next: (exams) => this.exams.set(exams),
    });
  }

  generate() {
    if (!this.gen.courseId) return;
    this.generating.set(true);
    const types = this.gen.type === 'both' ? ['mcq', 'open_ended'] : [this.gen.type];
    this.http.post<any>(`${this.base}/questions/generate`, {
      course_id: this.gen.courseId,
      num_questions: this.gen.count,
      difficulty: this.gen.difficulty,
      question_types: types,
      bloom_level: this.gen.bloom || null,
    }).subscribe({
      next: (r) => {
        this.generating.set(false);
        this.genMeta.set(r);
        this.notify('ok', `${r.count} question(s) générée(s) en brouillon — relecture requise.`);
        this.loadBank();
      },
      error: (e) => {
        this.generating.set(false);
        this.notify('error', `Échec de génération : ${e.error?.detail ?? e.message}`);
      },
    });
  }

  review(q: Question, decision: 'approved' | 'rejected') {
    const comment = decision === 'rejected' ? window.prompt('Commentaire de rejet (obligatoire) :') ?? '' : null;
    if (decision === 'rejected' && !comment) return;
    this.http.post(`${this.base}/questions/${q.id}/review`, { decision, comment }).subscribe({
      next: () => { this.notify('ok', 'Décision enregistrée.'); this.loadBank(); },
      error: (e) => this.notify('error', e.error?.detail ?? 'Erreur'),
    });
  }

  archive(q: Question) {
    this.http.post(`${this.base}/questions/${q.id}/archive`, {}).subscribe({
      next: () => { this.notify('ok', 'Question archivée.'); this.loadBank(); },
    });
  }

  openRefine(q: Question) { this.refining.set(q); this.refineInstruction = ''; }

  submitRefine() {
    const q = this.refining()!;
    if (!this.refineInstruction.trim()) return;
    this.refineBusy.set(true);
    this.http.post<any>(`${this.base}/questions/${q.id}/refine`, { instruction: this.refineInstruction }).subscribe({
      next: (r) => {
        this.refineBusy.set(false);
        this.refining.set(null);
        this.notify('ok', `Affinage appliqué : ${r.changes_made?.slice(0, 120)}`);
        this.loadBank();
      },
      error: () => this.refineBusy.set(false),
    });
  }

  makeSimilar(q: Question) {
    this.http.post<any>(`${this.base}/questions/${q.id}/similar`, { num_questions: 2 }).subscribe({
      next: (r) => { this.notify('ok', `${r.questions.length} variante(s) générée(s) depuis la question.`); this.loadBank(); },
      error: (e) => this.notify('error', e.error?.detail ?? 'Erreur'),
    });
  }

  loadExamQuestions() {
    if (!this.selectedExamId()) { this.examQuestions.set([]); return; }
    this.http.get<any>(`${this.base}/exams/${this.selectedExamId()}/questions`).subscribe({
      next: (r) => this.examQuestions.set(r.items),
    });
  }

  attach(q: Question) {
    this.http.post(`${this.base}/exams/${this.selectedExamId()}/questions`, {
      question_id: q.id, points: 1,
    }).subscribe({
      next: () => { this.notify('ok', 'Question attachée.'); this.loadExamQuestions(); },
      error: (e) => this.notify('error', e.error?.detail ?? 'Erreur'),
    });
  }

  generateSimilarExam() {
    this.http.post<any>(`${this.base}/exams/${this.selectedExamId()}/similar`, { variants_per_question: 1 }).subscribe({
      next: (r) => {
        this.similarResult.set(r);
        this.loadExams();
        this.notify('ok', 'Examen variant généré en brouillon — relecture avant publication.');
      },
      error: (e) => this.notify('error', e.error?.detail ?? 'Erreur'),
    });
  }

  publishExam() {
    this.publishing.set(true);
    this.http.post(`${this.base}/exams/${this.selectedExamId()}/publish`, {}).subscribe({
      next: () => { this.publishing.set(false); this.notify('ok', 'Examen publié.'); this.loadExams(); },
      error: (e) => { this.publishing.set(false); this.notify('error', e.error?.detail ?? 'Erreur'); },
    });
  }
}
