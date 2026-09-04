clear
use "usa_00011.dta"

// burdened rate (only paying household)
gen ownbdn = (mortamt1 / hhincome * 12 > 0.3) if mortamt1 > 0 & hhincome > 0
gen rentbdn = (rentgrs / hhincome * 12 > 0.3) if rentgrs > 0 & hhincome > 0

gen wt_ownbdn = ownbdn * hhwt
gen wt_rentbdn = rentbdn * hhwt

gen wt_own = hhwt if mortamt1 > 0 & hhincome > 0
gen wt_rent = hhwt if rentgrs > 0 & hhincome > 0

collapse (sum) wt_ownbdn wt_own wt_rentbdn wt_rent, by(year statefip puma vetstat )

gen ownbdnrt = wt_ownbdn / wt_own
gen rntbdnrt = wt_rentbdn / wt_rent

save bdnrt_4split_noownshp.dta, replace

//reload for the rest

use "usa_00011.dta", clear
drop if vetstat == 0
// create binary variable disability
gen disb = (diffrem == 2 | diffphys == 2 | diffmob == 2 | diffcare == 2 | diffsens == 2)

collapse (mean) educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb, ///
    by(year statefip puma vetstat)

merge 1:1 year statefip puma vetstat  using bdnrt_4split_noownshp.dta

rename statefip state
save "collapsed_4split_413_noownshp.dta"

// puma to county 
joinby state puma using "puma_to_county.dta"
foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb {
    gen `var'_wt = `var' * afact
}
collapse (sum) ownbdnrt_wt rntbdnrt_wt educ_wt empstat_wt looking_wt ///
    inctot_wt poverty_wt vet01ltr_wt vet90x01_wt vet75x90_wt disb_wt afact, ///
    by(year countyfip  vetstat)
	
foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb {
    replace `var'_wt = `var'_wt / afact
}

save "county_4split_413_noownshp.dta"

// county to coc
joinby countyfip using "county_coc_match.dta"
foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb {
    gen `var'_cocwt = `var'_wt * pct_float
}
collapse (sum) ownbdnrt_cocwt rntbdnrt_cocwt educ_cocwt empstat_cocwt looking_cocwt inctot_cocwt ///
    poverty_cocwt vet01ltr_cocwt vet90x01_cocwt vet75x90_cocwt disb_cocwt pct_float, ///
    by(year coc_number  vetstat)
	
foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb {
    gen `var' = `var'_cocwt / pct_float
    drop `var'_cocwt
}

save "coc_4split_noownshp.dta"
