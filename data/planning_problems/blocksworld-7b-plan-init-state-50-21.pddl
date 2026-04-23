

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b6)
(on b3 b4)
(ontable b4)
(ontable b5)
(on b6 b5)
(ontable b7)
(clear b1)
(clear b2)
(clear b3)
(clear b7)
)

(:goal
(and
(on b1 b2)
(on b2 b3)
(on b4 b1)
(on b5 b6)
(on b7 b5))
)
)


