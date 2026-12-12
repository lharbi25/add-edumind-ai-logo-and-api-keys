import { Routes } from '@angular/router';
import { authGuard } from './core/guards/auth.guard';
import { roleGuard } from './core/guards/role.guard';

export const routes: Routes = [
  {
    path: 'login',
    loadComponent: () => import('./features/login/login.component').then((m) => m.LoginComponent),
  },
  {
    path: 'admin',
    canActivate: [authGuard, roleGuard(['admin'])],
    canActivateChild: [authGuard, roleGuard(['admin'])],
    loadComponent: () => import('./features/admin/admin-dashboard.component').then((m) => m.AdminDashboardComponent),
    children: [
      {
        path: 'rooms',
        loadComponent: () => import('./features/admin/admin-rooms.component').then((m) => m.AdminRoomsComponent),
      },
      {
        path: 'exams',
        loadComponent: () => import('./features/admin/admin-exams.component').then((m) => m.AdminExamsComponent),
      },
      {
        path: 'audit',
        loadComponent: () => import('./features/admin/admin-audit.component').then((m) => m.AdminAuditComponent),
      },
      {
        path: 'users',
        loadComponent: () => import('./features/admin/admin-users.component').then((m) => m.AdminUsersComponent),
      },
      {
        path: 'proctoring',
        loadComponent: () => import('./features/proctoring/proctoring-console.component').then((m) => m.ProctoringConsoleComponent),
      },
    ],
  },
  {
    path: 'supervisor',
    canActivate: [authGuard, roleGuard(['supervisor', 'admin'])],
    loadComponent: () => import('./features/supervisor/supervisor-dashboard.component').then((m) => m.SupervisorDashboardComponent),
  },
  {
    path: 'teacher',
    canActivate: [authGuard, roleGuard(['teacher', 'admin'])],
    loadComponent: () => import('./features/teacher/teacher-dashboard.component').then((m) => m.TeacherDashboardComponent),
  },
  {
    path: 'teacher/knowledge',
    canActivate: [authGuard, roleGuard(['teacher', 'admin'])],
    loadComponent: () => import('./features/teacher/teacher-knowledge.component').then((m) => m.TeacherKnowledgeComponent),
  },
  {
    path: 'teacher/questions',
    canActivate: [authGuard, roleGuard(['teacher', 'admin'])],
    loadComponent: () => import('./features/teacher/teacher-questions.component').then((m) => m.TeacherQuestionsComponent),
  },
  {
    path: 'teacher/assistants',
    canActivate: [authGuard, roleGuard(['teacher', 'admin'])],
    loadComponent: () => import('./features/teacher/teacher-assistants.component').then((m) => m.TeacherAssistantsComponent),
  },
  {
    path: 'orchestrator',
    canActivate: [authGuard, roleGuard(['admin', 'teacher'])],
    loadComponent: () => import('./features/orchestrator/orchestrator.component').then((m) => m.OrchestratorComponent),
  },
  {
    path: 'proctoring',
    canActivate: [authGuard, roleGuard(['admin', 'teacher'])],
    loadComponent: () => import('./features/proctoring/proctoring-console.component').then((m) => m.ProctoringConsoleComponent),
  },
  {
    path: 'student',
    canActivate: [authGuard, roleGuard(['student', 'teacher', 'admin'])],
    loadComponent: () => import('./features/student/student-dashboard.component').then((m) => m.StudentDashboardComponent),
  },
  {
    path: 'student/knowledge',
    canActivate: [authGuard, roleGuard(['student', 'teacher', 'admin'])],
    loadComponent: () => import('./features/student/student-knowledge.component').then((m) => m.StudentKnowledgeComponent),
  },
  {
    path: 'student/tutor',
    canActivate: [authGuard, roleGuard(['student', 'teacher', 'admin'])],
    loadComponent: () => import('./features/student/student-tutor.component').then((m) => m.StudentTutorComponent),
  },
  { path: '', redirectTo: '/login', pathMatch: 'full' },
  { path: '**', redirectTo: '/login' },
];
