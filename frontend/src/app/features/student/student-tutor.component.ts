/* Student: Socratic AI tutor — conversations, exercises, spaced review plan. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { LearningService } from '../../core/services/learning.service';
import { TutorService } from '../../core/services/tutor.service';
import { Course } from '../../core/models/learning.model';
import {
  ExerciseResponse,
  ReviewPlan,
  TutorConversationSummary,
  TutorConversationView,
  TutorMessage,
} from '../../core/models/tutor.model';

@Component({
  selector: 'app-student-tutor',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Accompagnement IA</p>
          <h1 class="page-title">Tuteur pédagogique</h1>
          <p class="page-subtitle">
            Le tuteur suit la méthode socratique : il questionne, guide par indices et confronte les idées
            reçues — en s'appuyant sur les supports indexés et tes résultats réels.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="tutor-error">{{ error() }}</div>
      }

      <div class="card flex flex-col gap-3 p-5 sm:flex-row sm:flex-wrap sm:items-end" data-testid="tutor-setup">
        <div class="min-w-[16rem] flex-1">
          <label class="label">Cours</label>
          <select [value]="selectedCourseId()" (change)="onCourseChange($any($event.target).value)" class="select">
            @for (course of courses(); track course.id) {
              <option [value]="course.id">{{ course.code }} — {{ course.title }}</option>
            }
          </select>
        </div>
        <div class="flex flex-wrap gap-2">
          <button (click)="start()" [disabled]="!selectedCourseId() || loading()" class="btn-primary">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.347a1.125 1.125 0 0 1 0 1.972l-11.54 6.347a1.125 1.125 0 0 1-1.667-.986V5.653Z" /></svg>
            Démarrer une séance
          </button>
          <button (click)="loadReviewPlan()" [disabled]="!selectedCourseId()" class="btn-secondary">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 0 1 2.25-2.25h13.5A2.25 2.25 0 0 1 21 7.5v11.25m-18 0A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75m-18 0v-7.5A2.25 2.25 0 0 1 5.25 9h13.5A2.25 2.25 0 0 1 21 11.25v7.5" /></svg>
            Plan de révision (FSRS)
          </button>
          <button (click)="generateExercise()" [disabled]="!selectedCourseId() || loading()" class="btn-success">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9.53 16.122a3 3 0 0 0-5.78 1.128 2.25 2.25 0 0 1-2.4 2.245 4.5 4.5 0 0 0 8.4-2.245c0-.399-.078-.78-.22-1.128Zm0 0a15.998 15.998 0 0 0 3.388-1.62m-5.043-.025a15.994 15.994 0 0 1 1.622-3.395m3.42 3.42a15.995 15.995 0 0 0 4.764-4.648l3.876-5.814a1.151 1.151 0 0 0-1.597-1.597L14.146 6.32a15.996 15.996 0 0 0-4.649 4.763m3.42 3.42a6.776 6.776 0 0 0-3.42-3.42" /></svg>
            Exercice personnalisé
          </button>
        </div>
      </div>

      @if (conversationsLoading()) {
        <div class="card p-4 text-sm text-ink-500" data-testid="tutor-history-loading">
          Chargement de tes séances précédentes…
        </div>
      } @else if (conversationsError()) {
        <div class="alert-error" data-testid="tutor-history-error">{{ conversationsError() }}</div>
      } @else if (conversations().length) {
        <section class="card" data-testid="tutor-history">
          <div class="card-header">
            <div>
              <h2 class="section-title">Séances précédentes</h2>
              <p class="section-subtitle">Reprends une séance là où tu l'avais laissée.</p>
            </div>
          </div>
          <div class="card-body space-y-2">
            @for (c of conversations(); track c.id) {
              <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-xl border border-ink-100 px-3 py-2 text-sm"
                   [ngClass]="conversation()?.id === c.id ? 'border-brand-200 bg-brand-50' : ''">
                <div class="min-w-0">
                  <span class="font-medium text-ink-800">{{ c.title }}</span>
                  <span class="badge-blue ml-2">{{ c.socratic_state }}</span>
                  <p class="text-xs text-ink-400">dernière activité {{ c.updated_at | date:'short' }}</p>
                </div>
                <button (click)="resume(c.id)" [disabled]="resumingId() === c.id" class="btn-secondary" data-testid="tutor-resume">
                  {{ resumingId() === c.id ? '…' : 'Reprendre' }}
                </button>
              </div>
            }
          </div>
        </section>
      }

      @if (conversation(); as c) {
        <section class="card" data-testid="tutor-conversation">
          <div class="card-header">
            <div>
              <h2 class="section-title">{{ c.title }}</h2>
              <p class="section-subtitle">Une séance guidée, pas à pas.</p>
            </div>
            <span class="badge-purple" data-testid="socratic-state">état socratique : {{ c.socratic_state }}</span>
          </div>          <div class="card-body">
            <div class="mb-4 max-h-[440px] space-y-3 overflow-y-auto pr-1" data-testid="tutor-messages">
              @for (message of c.messages; track message.id) {
                <div class="max-w-[85%] rounded-2xl p-3 text-sm" [ngClass]="message.role === 'student' ? 'ml-auto bg-blue-50' : 'bg-ink-50'">
                  <div class="mb-1 flex items-center gap-2 text-xs font-bold" [ngClass]="message.role === 'student' ? 'text-blue-700' : 'text-ink-500'">
                    @if (message.role === 'student') {
                      <span class="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100">M</span> Moi
                    } @else {
                      <span class="flex h-6 w-6 items-center justify-center rounded-full bg-brand-100 text-brand-700">T</span> Tuteur
                    }
                  </div>
                  <p class="whitespace-pre-line leading-relaxed text-ink-800">{{ message.content }}</p>
                  @if (message.citations.length) {
                    <div class="mt-2 border-l-2 border-mint-400 pl-2 text-xs text-ink-500">
                      <span class="font-semibold">Sources :</span>
                      @for (citation of message.citations; track citation.snippet) {
                        <div>{{ citation.document_title }}@if (citation.page) { — p. {{ citation.page }} }</div>
                      }
                    </div>
                  }
                </div>
              }
            </div>
            <form (ngSubmit)="send()" class="flex gap-2">
              <input type="text" [value]="draft()" (input)="draft.set($any($event.target).value)" placeholder="Votre réponse…" class="input flex-1" />
              <button type="submit" [disabled]="!draft().trim() || sending()" class="btn-primary">
                {{ sending() ? '…' : 'Envoyer' }}
              </button>
            </form>
          </div>
        </section>
      }

      @if (reviewPlan(); as plan) {
        <section class="card" data-testid="review-plan">
          <div class="card-header">
            <div>
              <h2 class="section-title">Plan de révision espacée</h2>
              <p class="section-subtitle">Répétition espacée calibrée sur ta maîtrise réelle.</p>
            </div>
            <span class="badge" [ngClass]="urgencyClass(plan.urgency.urgency)">urgence : {{ plan.urgency.urgency }}</span>
          </div>
          <div class="card-body">
            <div class="mb-3 rounded-xl border border-brand-100 bg-brand-50 p-3 text-sm text-brand-800">{{ plan.urgency.recommendation }}</div>
            <div class="space-y-2">
              @for (concept of plan.concepts; track concept.concept) {
                <div class="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-ink-100 px-3 py-2 text-sm">
                  <span class="font-medium text-ink-800">{{ concept.concept }}</span>
                  <span class="badge-blue">FSRS {{ concept.fsrs_rating }}/4</span>
                  <span class="text-xs text-ink-500">stabilité {{ concept.stability_days }} j</span>
                  <span class="text-xs text-ink-500">à revoir le {{ concept.due | date:'shortDate' }}</span>
                </div>
              } @empty {
                <p class="text-sm text-ink-400">Passe une épreuve blanche pour construire ton plan de révision.</p>
              }
            </div>
          </div>
        </section>
      }

      @if (exercise(); as ex) {
        <section class="card" data-testid="exercise">
          <div class="card-header">
            <h2 class="section-title">Exercice personnalisé</h2>
            <span class="badge-amber">cible : {{ ex.target_concept }}</span>
          </div>
          <div class="card-body">
            <p class="text-sm leading-relaxed text-ink-800">{{ ex.exercise }}</p>
            @if (ex.citation) {
              <p class="mt-3 text-xs text-ink-400">
                Source : {{ ex.citation.document_title }}@if (ex.citation.page) { — p. {{ ex.citation.page }} }
              </p>
            }
          </div>
        </section>
      }
    </div>
  `,
})
export class StudentTutorComponent implements OnInit {
  private learningService = inject(LearningService);
  private tutorService = inject(TutorService);

  readonly courses = signal<Course[]>([]);
  readonly selectedCourseId = signal('');
  readonly conversation = signal<TutorConversationView | null>(null);
  readonly reviewPlan = signal<ReviewPlan | null>(null);
  readonly exercise = signal<ExerciseResponse | null>(null);
  readonly draft = signal('');
  readonly loading = signal(false);
  readonly sending = signal(false);
  readonly error = signal('');
  readonly conversations = signal<TutorConversationSummary[]>([]);
  readonly conversationsLoading = signal(false);
  readonly conversationsError = signal('');
  readonly resumingId = signal('');

  ngOnInit(): void {
    this.learningService.listCourses().subscribe((courses) => {
      this.courses.set(courses);
      if (courses.length) {
        this.selectedCourseId.set(courses[0].id);
        this.loadConversations();
      }
    });
  }

  onCourseChange(courseId: string): void {
    this.selectedCourseId.set(courseId);
    this.conversation.set(null);
    this.reviewPlan.set(null);
    this.exercise.set(null);
    this.loadConversations();
  }

  loadConversations(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.conversationsLoading.set(true);
    this.conversationsError.set('');
    this.tutorService.listConversations(courseId).subscribe({
      next: (result) => {
        this.conversations.set(result.items);
        this.conversationsLoading.set(false);
      },
      error: () => {
        this.conversationsLoading.set(false);
        this.conversationsError.set(
          'Impossible de charger tes séances précédentes — actualise la page pour réessayer.'
        );
      },
    });
  }

  resume(conversationId: string): void {
    this.resumingId.set(conversationId);
    this.error.set('');
    this.tutorService.getConversation(conversationId).subscribe({
      next: (c) => {
        // Keep the course selector consistent with the resumed conversation.
        if (c.course_id !== this.selectedCourseId()) {
          this.selectedCourseId.set(c.course_id);
        }
        this.conversation.set(c);
        this.resumingId.set('');
      },
      error: () => {
        this.resumingId.set('');
        this.error.set('Impossible de reprendre cette séance.');
      },
    });
  }

  start(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.loading.set(true);
    this.error.set('');
    this.tutorService.startConversation(courseId).subscribe({
      next: (c) => {
        this.conversation.set(c);
        this.loading.set(false);
        this.loadConversations();
      },
      error: () => {
        this.loading.set(false);
        this.error.set('Impossible de démarrer la séance.');
      },
    });
  }

  send(): void {
    const conversation = this.conversation();
    const text = this.draft().trim();
    if (!conversation || !text) return;
    this.sending.set(true);
    this.tutorService.sendMessage(conversation.id, text).subscribe({
      next: (turn) => {
        this.appendStudentMessage(text, turn);
        this.draft.set('');
        this.sending.set(false);
        this.loadConversations();
      },
      error: () => {
        this.sending.set(false);
        this.error.set("L'envoi a échoué.");
      },
    });
  }

  private appendStudentMessage(text: string, turn: { socratic_state: string; reply: string; citations: any[] }): void {
    const conversation = this.conversation();
    if (!conversation) return;
    const studentMsg: Partial<TutorMessage> = {
      id: `local-${Date.now()}-s`,
      role: 'student',
      content: text,
      citations: [],
      state_after: turn.socratic_state,
      created_at: new Date().toISOString(),
    };
    const tutorMsg: Partial<TutorMessage> = {
      id: `local-${Date.now()}-t`,
      role: 'tutor',
      content: turn.reply,
      citations: turn.citations,
      state_after: turn.socratic_state,
      created_at: new Date().toISOString(),
    };
    this.conversation.set({
      ...conversation,
      socratic_state: turn.socratic_state as typeof conversation.socratic_state,
      messages: [...conversation.messages, studentMsg as TutorMessage, tutorMsg as TutorMessage],
    });
  }

  loadReviewPlan(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.tutorService.reviewPlan(courseId).subscribe({
      next: (plan) => this.reviewPlan.set(plan),
    });
  }

  generateExercise(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.loading.set(true);
    this.tutorService.exercise(courseId).subscribe({
      next: (ex) => {
        this.exercise.set(ex);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.error.set("La génération de l'exercice a échoué.");
      },
    });
  }

  urgencyClass(urgency: string): string {
    if (urgency === 'critical') return 'badge-red';
    if (urgency === 'high') return 'badge-amber';
    if (urgency === 'normal') return 'badge-blue';
    return 'badge-slate';
  }
}
