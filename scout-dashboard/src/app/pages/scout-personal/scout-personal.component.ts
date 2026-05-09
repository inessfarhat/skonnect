import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, ScoutInput, ScoutPrediction } from '../../services/api.service';

@Component({
  selector: 'app-scout-personal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './scout-personal.component.html',
  styleUrls: ['./scout-personal.component.scss']
})
export class ScoutPersonalComponent implements OnInit {

  scout: ScoutInput = {
    membre_id: 1,
    presence_score: 0.8,
    participation_score: 0.75,
    discipline_score: 0.85,
    categories_visited: 4,
    nb_accidents: 0,
    scout_level_num: 3,
    n_saisons: 5
  };

  prediction: ScoutPrediction | null = null;
  predicting = false;

  constructor(private api: ApiService) {}

  ngOnInit(): void {}

  predict(): void {
    this.predicting = true;
    this.prediction = null;
    this.api.predictScoutFull(this.scout).subscribe({
      next: (r) => { this.prediction = r; this.predicting = false; },
      error: () => { this.predicting = false; }
    });
  }

  churnColor(prob: number): string {
    if (prob >= 0.5) return '#ef4444';
    if (prob >= 0.25) return '#f59e0b';
    return '#22c55e';
  }
}
