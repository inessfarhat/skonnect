import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
import { AppLayoutComponent } from './layout/app-layout/app-layout.component';

const routes: Routes = [
  {
    path: '',
    redirectTo: 'home',
    pathMatch: 'full'
  },
  {
    path: 'home',
    loadComponent: () =>
      import('./pages/home/home.component').then(m => m.HomeComponent)
  },
  {
    path: '',
    component: AppLayoutComponent,
    children: [
      {
        path: 'overview',
        loadComponent: () =>
          import('./pages/overview/overview.component').then(m => m.OverviewComponent)
      },
      {
        path: 'unit-performance',
        loadComponent: () =>
          import('./pages/unit-performance/unit-performance.component').then(m => m.UnitPerformanceComponent)
      },
      {
        path: 'members',
        loadComponent: () =>
          import('./pages/members/members.component').then(m => m.MembersComponent)
      },
      {
        path: 'scout-personal',
        loadComponent: () =>
          import('./pages/scout-personal/scout-personal.component').then(m => m.ScoutPersonalComponent)
      },
      {
        path: 'emergency/onsite',
        loadComponent: () =>
          import('./pages/emergency-onsite/emergency-onsite.component').then(m => m.EmergencyOnsiteComponent)
      },
      {
        path: 'emergency/regional',
        loadComponent: () =>
          import('./pages/emergency-regional/emergency-regional.component').then(m => m.EmergencyRegionalComponent)
      },
      {
        path: 'environmental',
        loadComponent: () =>
          import('./pages/environmental/environmental.component').then(m => m.EnvironmentalComponent)
      },
      {
        path: 'parent',
        loadComponent: () =>
          import('./pages/parent/parent.component').then(m => m.ParentComponent)
      },
      {
        path: 'sponsorship',
        loadComponent: () =>
          import('./pages/sponsorship/sponsorship.component').then(m => m.SponsorshipComponent)
      },
      {
        path: 'budget',
        loadComponent: () =>
          import('./pages/budget/budget.component').then(m => m.BudgetComponent)
      },
      {
        path: 'activities',
        loadComponent: () =>
          import('./pages/activities/activities.component').then(m => m.ActivitiesComponent)
      }
    ]
  },
  {
    path: '**',
    redirectTo: 'home'
  }
];

@NgModule({
  imports: [RouterModule.forRoot(routes)],
  exports: [RouterModule]
})
export class AppRoutingModule {}