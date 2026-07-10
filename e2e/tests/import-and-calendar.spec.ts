import { expect, test } from '@playwright/test';
import path from 'node:path';

const FIXTURE = path.resolve(__dirname, '../../backend/tests/fixtures/activity_stock.xml');

test('import a statement and see daily P&L on the calendar', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('WeatherSniper Trade Journal')).toBeVisible();

  // Import a synthetic Activity Flex XML through the UI.
  await page.getByRole('button', { name: 'Imports' }).click();
  await page.setInputFiles('input[type="file"]', FIXTURE);
  await expect(page.getByText(/\d+ imported/).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('activity_stock.xml').first()).toBeVisible();

  // Back to the calendar; navigate to March 2026.
  await page.getByRole('button', { name: 'Calendar' }).click();
  await page.getByLabel('Year').selectOption('2026');
  for (let i = 0; i < 14; i++) {
    const month = (await page.locator('h2').first().textContent()) ?? '';
    const year = await page.getByLabel('Year').inputValue();
    if (month.trim().startsWith('March') && year === '2026') break;
    await page.getByLabel('Previous month').click();
  }
  await expect(page.locator('h2').first()).toHaveText(/March/);

  // AAPL round trip: +548.00 realized on 2026-03-03.
  const day = page.locator('[data-date="2026-03-03"]');
  await expect(day).toBeVisible();
  await expect(day).toContainText('548');

  // Open the day detail drawer; the FIFO match and masked account are shown.
  await day.click();
  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText('AAPL').first()).toBeVisible();
  await expect(drawer.getByText('548.00').first()).toBeVisible();
  await expect(drawer.getByText('U***4321').first()).toBeVisible();
  await expect(page.getByText('U7654321')).toHaveCount(0); // never unmasked

  // Escape closes the drawer.
  await page.keyboard.press('Escape');
  await expect(drawer).toHaveCount(0);
});
