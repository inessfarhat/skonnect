import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule, RouterLinkActive } from '@angular/router';

@Component({
  selector: 'app-topnav',
  standalone: true,
  imports: [CommonModule, RouterModule, RouterLinkActive],
  templateUrl: './topnav.component.html',
  styleUrls: ['./topnav.component.scss']
})
export class TopnavComponent implements OnInit {

  currentDate = '';

  navLinks = [
    { label: 'Dashboard',        route: '/overview' },
    { label: 'Unit Performance', route: '/unit-performance' },
    { label: 'Members',          route: '/members' },
    { label: 'Activities',       route: '/activities' },
    { label: 'Finances',         route: '/budget' },
    { label: 'Sponsorship',      route: '/sponsorship' },
    { label: 'Safety',           route: '/emergency/onsite' },
    { label: 'Environment',      route: '/environmental' },
  ];

  ngOnInit(): void {
    this.currentDate = new Date().toLocaleDateString('en-GB', {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
      year: 'numeric'
    });
  }
}