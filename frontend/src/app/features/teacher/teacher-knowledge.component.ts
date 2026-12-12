/* Teacher: course knowledge base — upload documents, monitor ingestion, retry failures. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { LearningService } from '../../core/services/learning.service';
import { KnowledgeService } from '../../core/services/knowledge.service';
import { Course } from '../../core/models/learning.model';
import { KnowledgeDocument } from '../../core/models/knowledge.model';

@Component({
  selector: 'app-teacher-knowledge',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Supports pédagogiques</p>
          <h1 class="page-title">Base de connaissances du cours</h1>
          <p class="page-subtitle">
            Téléversez les supports de cours (PDF, TXT, MD ≤ 20 Mo) : ils sont découpés en passages,
            indexés par embeddings et servent de sources citées aux réponses des étudiants.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="knowledge-error">{{ error() }}</div>
      }

      <div class="card flex flex-wrap items-end gap-4 p-5">
        <div class="min-w-[16rem] flex-1">
          <label class="label">Cours</label>
          <select [value]="selectedCourseId()" (change)="onCourseChange($any($event.target).value)" class="select">
            @for (course of courses(); track course.id) {
              <option [value]="course.id">{{ course.code }} — {{ course.title }}</option>
            }
          </select>
        </div>
        <span class="badge-blue">{{ documents().length }} document(s)</span>
      </div>

      <div class="card-pad" data-testid="upload-form">
        <div class="mb-3 flex items-center gap-2">
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5" /></svg>
          </span>
          <div>
            <h2 class="section-title">Nouveau document</h2>
            <p class="section-subtitle">Le traitement est asynchrone et entièrement tracé.</p>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <input type="file" accept=".pdf,.txt,.md" (change)="onFileSelected($event)" class="block w-full max-w-sm cursor-pointer rounded-xl border border-ink-200 bg-ink-50/50 text-sm text-ink-500 file:mr-3 file:border-0 file:bg-brand-600 file:px-4 file:py-2.5 file:text-sm file:font-semibold file:text-white hover:file:bg-brand-700" />
          <button (click)="upload()" [disabled]="!selectedFile() || uploading()" class="btn-primary">
            @if (uploading()) {
              <svg class="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 0 1 8-8V0C5.373 0 0 5.373 0 12h4Z"></path></svg>
              Téléversement + ingestion…
            } @else {
              <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 16.5V9.75m0 0 3 3m-3-3-3 3M6.75 19.5a4.5 4.5 0 0 1-1.41-8.775 5.25 5.25 0 0 1 10.233-2.33 3 3 0 0 1 3.758 3.848Z" /></svg>
              Téléverser et indexer
            }
          </button>
        </div>
        <p class="hint">Validation : type et taille contrôlés ; empreinte SHA-256 enregistrée.</p>
      </div>

      <div class="table-wrap" data-testid="document-list">
        <div class="card-header">
          <h2 class="section-title">Documents indexés</h2>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Titre</th>
                <th>Type</th>
                <th>Taille</th>
                <th>Passages</th>
                <th>Statut</th>
                <th>Job</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              @for (doc of documents(); track doc.id) {
                <tr>
                  <td class="font-semibold text-ink-900">{{ doc.title }}</td>
                  <td class="uppercase text-ink-500">{{ doc.file_type }}</td>
                  <td>{{ doc.file_size_bytes / 1024 | number:'1.0-0' }} Ko</td>
                  <td>{{ doc.chunk_count }}</td>
                  <td>
                    <span class="badge" [ngClass]="statusClass(doc.status)">{{ doc.status }}</span>
                  </td>
                  <td class="text-xs text-ink-500">
                    {{ doc.job?.status }}{{ doc.job?.attempts ? ' (' + doc.job?.attempts + ' essai(s))' : '' }}
                    @if (doc.job?.error_message) {
                      <div class="max-w-xs truncate text-rose-500" [title]="doc.job?.error_message">{{ doc.job?.error_message }}</div>
                    }
                  </td>
                  <td>
                    @if (doc.status === 'failed') {
                      <button (click)="reingest(doc)" class="link-action">Réessayer</button>
                    } @else {
                      <span class="text-xs text-ink-400">—</span>
                    }
                  </td>
                </tr>
              } @empty {
                <tr>
                  <td colspan="7">
                    <div class="empty-state border-0">
                      <div class="empty-icon">
                        <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /></svg>
                      </div>
                      <p class="text-sm font-semibold text-ink-700">Aucun document indexé pour ce cours</p>
                      <p class="text-sm text-ink-500">Téléversez un support pour démarrer l'indexation.</p>
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
})
export class TeacherKnowledgeComponent implements OnInit {
  private learningService = inject(LearningService);
  private knowledgeService = inject(KnowledgeService);

  readonly courses = signal<Course[]>([]);
  readonly selectedCourseId = signal('');
  readonly documents = signal<KnowledgeDocument[]>([]);
  readonly selectedFile = signal<File | null>(null);
  readonly uploading = signal(false);
  readonly error = signal('');

  ngOnInit(): void {
    this.learningService.listCourses().subscribe((courses) => {
      this.courses.set(courses);
      if (courses.length) {
        this.selectedCourseId.set(courses[0].id);
        this.loadDocuments();
      }
    });
  }

  onCourseChange(courseId: string): void {
    this.selectedCourseId.set(courseId);
    this.loadDocuments();
  }

  loadDocuments(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.knowledgeService.listDocuments(courseId).subscribe({
      next: (body) => this.documents.set(body.items),
      error: () => this.error.set('Impossible de charger les documents.'),
    });
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedFile.set(input.files?.[0] ?? null);
  }

  upload(): void {
    const file = this.selectedFile();
    const courseId = this.selectedCourseId();
    if (!file || !courseId) return;
    this.uploading.set(true);
    this.error.set('');
    this.knowledgeService.uploadDocument(courseId, file).subscribe({
      next: () => {
        this.uploading.set(false);
        this.selectedFile.set(null);
        this.loadDocuments();
      },
      error: (err) => {
        this.uploading.set(false);
        const code = err?.error?.error?.code;
        this.error.set(
          code === 'FILE_TYPE_NOT_ALLOWED'
            ? 'Type de fichier non autorisé (PDF, TXT ou MD uniquement).'
            : code === 'FILE_TOO_LARGE'
              ? 'Fichier trop volumineux (20 Mo maximum).'
              : 'Le téléversement a échoué.'
        );
      },
    });
  }

  reingest(doc: KnowledgeDocument): void {
    this.knowledgeService
      .reingest(this.selectedCourseId(), doc.id)
      .subscribe({ next: () => this.loadDocuments() });
  }

  statusClass(status: string): string {
    if (status === 'ready') return 'badge-green';
    if (status === 'failed') return 'badge-red';
    return 'badge-amber';
  }
}
