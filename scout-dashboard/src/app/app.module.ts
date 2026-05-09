import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { HttpClientModule } from '@angular/common/http';
import { AppRoutingModule } from './app-routing.module';
import { AppComponent } from './app.component';
import { SidebarComponent } from './layout/sidebar/sidebar.component';
import { TopnavComponent } from './layout/topnav/topnav.component';
import { AppLayoutComponent } from './layout/app-layout/app-layout.component';
import { HomeComponent } from './pages/home/home.component';
import { OverviewComponent } from './pages/overview/overview.component';
import { UnitPerformanceComponent } from './pages/unit-performance/unit-performance.component';
import { MembersComponent } from './pages/members/members.component';
import { ScoutPersonalComponent } from './pages/scout-personal/scout-personal.component';
import { EmergencyOnsiteComponent } from './pages/emergency-onsite/emergency-onsite.component';
import { EmergencyRegionalComponent } from './pages/emergency-regional/emergency-regional.component';
import { EnvironmentalComponent } from './pages/environmental/environmental.component';
import { ParentComponent } from './pages/parent/parent.component';
import { SponsorshipComponent } from './pages/sponsorship/sponsorship.component';
import { BudgetComponent } from './pages/budget/budget.component';
import { ActivitiesComponent } from './pages/activities/activities.component';
@NgModule({
  declarations: [
    AppComponent,
 
  ],
  imports: [
    BrowserModule,
    HttpClientModule,
    AppRoutingModule,
    SidebarComponent,
    TopnavComponent,
    AppLayoutComponent,
    OverviewComponent,
  ],
  bootstrap: [AppComponent]
})
export class AppModule {}